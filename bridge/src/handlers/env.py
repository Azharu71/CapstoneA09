from datetime import datetime, timezone


def handle(ctx, node, p):
    ctx.db.upsert("env_read", {
        "room_id": ctx.db.room_id(), "measured_at": p.ts.isoformat(),
        "temperature_c": p.temp, "humidity_rh": p.rh,
    }, "room_id,measured_at")


def handle_legacy(ctx, node, p):
    """Format lama (node1ir/data): waktu pengukuran = waktu diterima bridge."""
    ctx.db.upsert("env_read", {
        "room_id": ctx.db.room_id(), "measured_at": datetime.now(timezone.utc).isoformat(),
        "temperature_c": p.temperature, "humidity_rh": p.humidity,
    }, "room_id,measured_at")
