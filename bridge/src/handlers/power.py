def handle(ctx, node, p):
    ctx.db.upsert("energy_read", {
        "room_id": ctx.db.room_id(), "measured_at": p.ts.isoformat(),
        "voltage_v": p.voltage, "current_a": p.current, "active_power_w": p.power,
        "energy_kwh": p.energy, "frequency_hz": p.freq, "power_factor": p.pf,
    }, "room_id,measured_at")
