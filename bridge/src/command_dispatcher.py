"""Tabel commands -> MQTT via Supabase Realtime + fallback polling aman."""
import asyncio
import json
import logging
import threading
from datetime import datetime, timedelta, timezone

from supabase import acreate_client

log = logging.getLogger("dispatcher")

TOPIC = {
    "door": "cmd/door",
    "light": "cmd/light",
    "ac": "cmd/ac",
    "schedule": "cmd/schedule",       # jadwal kuliah (Node 2)
    "ac_config": "cmd/ac_config",     # pengaturan AC per ruang (Node 1 IR)
}
# Dikirim retained dan tidak menunggu ack: Node yang baru menyala langsung menerima nilai terakhir.
RETAINED = {"schedule", "ac_config"}


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def dispatch_pending(cfg, db, client) -> None:
    for cmd in db.fetch_pending():
        cid, ctype = cmd["id"], cmd["type"]
        age = (datetime.now(timezone.utc) - _parse(cmd["created_at"])).total_seconds()
        if ctype not in RETAINED and age > cfg.cmd_max_age_s:
            db.fail_command(cid, f"kedaluwarsa ({int(age)} detik menunggu)")
            db.audit(f"dispatch.{ctype}", {"command_id": cid, "reason": "kedaluwarsa"}, "failed")
            log.warning("perintah %s kedaluwarsa, tidak dikirim", cid)
            continue
        if not db.claim_command(cid):
            continue  # sudah diambil pihak lain
        topic = f"classroom/{cfg.room_code}/{TOPIC[ctype]}"
        body = {"cmd_id": cid, **(cmd.get("payload") or {})}
        info = client.publish(topic, json.dumps(body), qos=1, retain=(ctype in RETAINED))
        try:
            info.wait_for_publish(timeout=5)
        except (ValueError, RuntimeError):
            pass
        if not info.is_published():
            db.fail_command(cid, "gagal publish ke broker")
            db.audit(f"dispatch.{ctype}", {"command_id": cid}, "failed")
            log.error("perintah %s gagal dipublish", cid)
        elif ctype in RETAINED:
            db.finish_command(cid)  # tidak menunggu ack; broker menyimpannya (retained)
        log.info("perintah %s (%s) dikirim ke %s", cid, ctype, topic)


def expire_unacked(cfg, db) -> None:
    before = (datetime.now(timezone.utc) - timedelta(seconds=cfg.ack_timeout_s)).isoformat()
    for cmd in db.stale_sent(before):
        db.fail_command(cmd["id"], "tidak ada ack dari Node")
        db.audit(f"dispatch.{cmd['type']}", {"command_id": cmd["id"], "reason": "tanpa ack"}, "failed")


async def _realtime_loop(cfg, wake_event: threading.Event, stop: threading.Event) -> None:
    """Mendengarkan event INSERT pada tabel public.commands via WebSocket Realtime."""
    while not stop.is_set():
        ac = None
        try:
            ac = await acreate_client(cfg.supabase_url, cfg.supabase_anon_key)
            await ac.auth.sign_in_with_password(
                {"email": cfg.bridge_email, "password": cfg.bridge_password}
            )
            session = await ac.auth.get_session()
            if session and session.access_token:
                await ac.realtime.set_auth(session.access_token)

            def on_command_insert(payload):
                log.debug("Realtime trigger pada tabel commands diterima")
                wake_event.set()

            channel = ac.channel(f"bridge-commands-{cfg.room_code}")
            await channel.on_postgres_changes(
                event="INSERT",
                schema="public",
                table="commands",
                callback=on_command_insert,
            ).subscribe()

            log.info("Supabase Realtime listener aktif untuk tabel commands")

            # Pertahankan koneksi & segarkan token sesi tiap 45 menit
            elapsed = 0
            while not stop.is_set():
                await asyncio.sleep(1)
                elapsed += 1
                if elapsed >= 2700:
                    refreshed = await ac.auth.refresh_session()
                    if refreshed and refreshed.session:
                        await ac.realtime.set_auth(refreshed.session.access_token)
                    elapsed = 0

        except Exception:  # noqa: BLE001
            log.warning("Koneksi Realtime commands terputus, mencoba sambung ulang dalam 10 detik...", exc_info=True)
            for _ in range(10):
                if stop.is_set():
                    break
                await asyncio.sleep(1)
        finally:
            if ac is not None:
                try:
                    await ac.realtime.close()
                except Exception:  # noqa: BLE001
                    pass


def _start_realtime_thread(cfg, wake_event: threading.Event, stop: threading.Event) -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_realtime_loop(cfg, wake_event, stop))
    finally:
        loop.close()


def run(cfg, db, client, stop) -> None:
    wake_event = threading.Event()
    rt_thread = threading.Thread(
        target=_start_realtime_thread,
        args=(cfg, wake_event, stop),
        name="commands-realtime",
        daemon=True,
    )
    rt_thread.start()

    # Gunakan interval cadangan minimal 60 detik agar tidak membanjiri API Gateway
    fallback_interval = max(int(getattr(cfg, "poll_seconds", 60)), 60)

    while not stop.is_set():
        wake_event.clear()
        try:
            dispatch_pending(cfg, db, client)
            expire_unacked(cfg, db)
        except Exception:  # noqa: BLE001  - jangan matikan thread karena gangguan sesaat
            log.exception("dispatcher error (internet putus atau database menolak)")

        # Tunggu hingga ada event Realtime baru ATAU timeout 60 detik
        deadline = datetime.now(timezone.utc) + timedelta(seconds=fallback_interval)
        while not stop.is_set() and not wake_event.is_set():
            remaining = (deadline - datetime.now(timezone.utc)).total_seconds()
            if remaining <= 0:
                break
            stop.wait(min(remaining, 0.5))
