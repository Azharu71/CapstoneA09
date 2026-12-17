"""Memetakan topik MQTT ke handler. Payload tidak valid ditolak dan dicatat tanpa menyentuh database."""
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from . import schemas as S
from .handlers import ack, device_state, env, occupancy, power, status

log = logging.getLogger("router")

NODES = {"node1cv", "node1ir", "node2", "node3"}
MAX_FUTURE = timedelta(minutes=5)  # ts lebih maju dari ini dianggap jam Node salah
MIN_VALID_TS = datetime(2024, 1, 1, tzinfo=timezone.utc)  # ts lebih lama = jam Node belum sinkron (epoch 1970)

ROUTES = {
    ("node1cv", "occupancy"): (S.OccupancyPayload, occupancy.handle),
    ("node1ir", "env"): (S.EnvPayload, env.handle),
    ("node1ir", "data"): (S.EnvLegacy, env.handle_legacy),   # format lama Node 1 IR (tanpa ts)
    ("node3", "power"): (S.PowerPayload, power.handle),
    ("node2", "door/state"): (S.DoorState, device_state.door),
    ("node2", "light/state"): (S.LightState, device_state.light),
    ("node1ir", "ac/state"): (S.AcState, device_state.ac),
}


@dataclass
class Context:
    db: object
    room_code: str


def process(ctx: Context, topic: str, payload: bytes, retained: bool = False) -> str:
    """Kembalikan 'ok', 'ignored', atau 'rejected' (memudahkan pengujian).
    retained=True: pesan lama yang disimpan broker. Data tetap disimpan (idempoten), tetapi TIDAK
    dianggap bukti Node sedang hidup, supaya Node yang sudah mati tidak tampil ONLINE."""
    parts = topic.split("/")
    if len(parts) < 4 or parts[0] != "classroom" or parts[1] != ctx.room_code:
        return "ignored"
    node, tail = parts[2], "/".join(parts[3:])
    if node not in NODES:
        return "ignored"
    try:
        if tail == "status":
            status.handle(ctx, node, payload.decode("utf-8"), retained)
            return "ok"
        if tail == "ack":
            ack.handle(ctx, node, S.AckPayload.model_validate(json.loads(payload)))
            if not retained:
                ctx.db.touch_node(node)
            return "ok"
        route = ROUTES.get((node, tail))
        if route is None:
            return "ignored"
        raw = json.loads(payload)
        # Topik lama node1ir/data yang isinya sudah berformat kontrak ({ts, temp, rh}) tetap diterima.
        if (node, tail) == ("node1ir", "data") and isinstance(raw, dict) and "temp" in raw:
            route = (S.EnvPayload, env.handle)
        model, handler = route
        p = model.model_validate(raw)
        ts = getattr(p, "ts", None)
        if ts is not None and ts > datetime.now(timezone.utc) + MAX_FUTURE:
            raise ValueError("ts lebih dari 5 menit di masa depan")
        if ts is not None and ts < MIN_VALID_TS:
            raise ValueError("ts sebelum 2024: jam Node belum sinkron NTP (terbaca epoch 1970)")
        handler(ctx, node, p)
        if not retained:
            ctx.db.touch_node(node)
        return "ok"
    except (ValidationError, ValueError, json.JSONDecodeError, UnicodeDecodeError) as e:
        log.warning("payload ditolak %s: %s", topic, str(e).replace("\n", " ")[:300])
        return "rejected"
