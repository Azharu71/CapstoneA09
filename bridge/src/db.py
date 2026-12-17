"""Akses Supabase. Bridge login sebagai akun Auth khusus (bukan service_role), sehingga RLS berlaku."""
import logging
import time
from datetime import datetime, timezone

import httpx
from postgrest.exceptions import APIError
from supabase import create_client

log = logging.getLogger("db")
NETWORK_ERRORS = (httpx.TransportError, OSError)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_auth_error(e: APIError) -> bool:
    return getattr(e, "code", "") in ("PGRST301", "PGRST303") or "JWT" in str(e)


class Database:
    def __init__(self, cfg, queue):
        self.cfg = cfg
        self.q = queue
        self.client = create_client(cfg.supabase_url, cfg.supabase_anon_key)
        self._room_id = None
        self._last_touch: dict[str, float] = {}

    # ---------- sesi ----------
    def login(self) -> None:
        self.client.auth.sign_in_with_password(
            {"email": self.cfg.bridge_email, "password": self.cfg.bridge_password}
        )
        log.info("login Supabase berhasil")

    def login_forever(self, stop) -> None:
        delay = 2
        while not stop.is_set():
            try:
                self.login()
                return
            except Exception as e:  # noqa: BLE001  - internet putus atau kredensial salah
                log.warning("login Supabase gagal (%s); coba lagi %ss", e, delay)
                stop.wait(delay)
                delay = min(delay * 2, 60)

    def _exec(self, fn):
        try:
            return fn()
        except APIError as e:
            if _is_auth_error(e):
                self.login()
                return fn()
            raise

    # ---------- master data (dengan cache agar boot saat offline tetap bisa) ----------
    def room_id(self) -> int:
        if self._room_id:
            return self._room_id
        try:
            rows = self._exec(lambda: self.client.table("rooms").select("room_id")
                              .eq("room_code", self.cfg.room_code).execute().data)
            if not rows:
                raise RuntimeError(f"ruang {self.cfg.room_code} tidak ada di tabel rooms (jalankan seed.sql)")
            self._room_id = int(rows[0]["room_id"])
            self.q.kv_set("room_id", str(self._room_id))
        except NETWORK_ERRORS:
            cached = self.q.kv_get("room_id")
            if cached is None:
                raise
            self._room_id = int(cached)
        return self._room_id

    def model_id(self, name: str):
        cache = getattr(self, "_model_cache", None)
        if cache is None:
            cache = {}
            self._model_cache = cache
        if name in cache:
            return cache[name]

        key = f"model:{name}"
        try:
            rows = self._exec(lambda: self.client.table("cv_models").select("model_id")
                              .eq("model_name", name).eq("is_active", True)
                              .order("deployed_at", desc=True).limit(1).execute().data)
            if rows:
                mid = int(rows[0]["model_id"])
                self.q.kv_set(key, str(mid))
                cache[name] = mid
                return mid
            return None
        except NETWORK_ERRORS:
            cached = self.q.kv_get(key)
            if cached is not None:
                mid = int(cached)
                cache[name] = mid
                return mid
            return None

    def upsert(self, table: str, row: dict, conflict: str, ignore_dup: bool = True,
               queue_on_fail: bool = True) -> bool:
        try:
            self._exec(lambda: self.client.table(table)
                       .upsert(row, on_conflict=conflict, ignore_duplicates=ignore_dup).execute())
            return True
        except NETWORK_ERRORS as e:
            if queue_on_fail:
                self.q.add(table, row, conflict, ignore_dup)
                log.warning("internet putus, %s masuk antrean (%s)", table, e)
            return False
        except APIError as e:
            log.error("database menolak %s: %s (data dibuang)", table, e)
            return False

    def flush_queue(self, batch: int = 100) -> int:
        sent = 0
        while True:
            rows = self.q.peek(batch)
            if not rows:
                return sent
            for qid, table, row, conflict, ignore_dup in rows:
                try:
                    self._exec(lambda: self.client.table(table)
                               .upsert(row, on_conflict=conflict, ignore_duplicates=ignore_dup).execute())
                except NETWORK_ERRORS:
                    return sent  # masih offline, coba lagi nanti
                except APIError as e:
                    log.error("antrean ditolak database %s: %s (dibuang)", table, e)
                self.q.delete(qid)
                sent += 1

    # ---------- status Node ----------
    def set_node(self, node: str, online: bool, touch: bool = True) -> None:
        online_set = getattr(self, '_online_nodes', None)
        if online_set is None:
            online_set = set()
            self._online_nodes = online_set
        if online:
            online_set.add(node)
        else:
            online_set.discard(node)
        """touch=False: ubah penanda online saja, last_seen dibiarkan (untuk pesan retained lama)."""
        row = {"room_id": self.room_id(), "node": node, "online": online}
        if touch:
            row["last_seen"] = now_iso()
        self.upsert("node_status", row, "room_id,node", ignore_dup=False, queue_on_fail=False)

    def touch_node(self, node: str, min_interval: float = 10.0) -> None:
        """Perbarui last_seen paling sering sekali per min_interval detik per Node."""
        now = time.monotonic()
        if now - self._last_touch.get(node, 0) < min_interval:
            return
        self._last_touch[node] = now
        online_set = getattr(self, '_online_nodes', None)
        if online_set is None:
            online_set = set()
            self._online_nodes = online_set
        if node in online_set:
            return
        self.set_node(node, True)
        online_set.add(node)

    def set_device_state(self, key: str, value: dict) -> None:
        self.upsert("device_state", {"room_id": self.room_id(), "key": key,
                                     "value": value, "updated_at": now_iso()},
                    "room_id,key", ignore_dup=False)

    # ---------- perintah ----------
    def fetch_pending(self, limit: int = 20):
        return self._exec(lambda: self.client.table("commands").select("*")
                          .eq("room_id", self.room_id()).eq("status", "pending")
                          .order("created_at").limit(limit).execute().data)

    def claim_command(self, cmd_id: int) -> bool:
        """pending -> sent secara atomik; False bila sudah diambil bridge lain."""
        res = self._exec(lambda: self.client.table("commands")
                         .update({"status": "sent", "sent_at": now_iso()})
                         .eq("id", cmd_id).eq("status", "pending").execute())
        return bool(res.data)

    def finish_command(self, cmd_id: int) -> None:
        self._exec(lambda: self.client.table("commands")
                   .update({"status": "done", "acked_at": now_iso()}).eq("id", cmd_id).execute())

    def fail_command(self, cmd_id: int, reason: str) -> None:
        self._exec(lambda: self.client.table("commands")
                   .update({"status": "failed", "error": reason}).eq("id", cmd_id).execute())

    def ack_command(self, cmd_id: int, ok: bool) -> None:
        patch = {"status": "done", "acked_at": now_iso()} if ok else \
                {"status": "failed", "error": "ditolak Node", "acked_at": now_iso()}
        self._exec(lambda: self.client.table("commands").update(patch)
                   .eq("id", cmd_id).eq("room_id", self.room_id()).execute())

    def stale_sent(self, before_iso: str):
        return self._exec(lambda: self.client.table("commands").select("id,type")
                          .eq("room_id", self.room_id()).eq("status", "sent")
                          .in_("type", ["door", "light", "ac"]).lt("sent_at", before_iso)
                          .execute().data)

    def audit(self, action: str, detail: dict, status: str = "success") -> None:
        try:
            self._exec(lambda: self.client.table("audit_log").insert(
                {"room_id": self.room_id(), "action": action, "detail": detail, "status": status}
            ).execute())
        except Exception as e:  # noqa: BLE001
            log.warning("audit_log gagal ditulis: %s", e)
