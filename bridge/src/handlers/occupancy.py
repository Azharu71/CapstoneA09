def handle(ctx, node, p):
    model_id = ctx.db.model_id(p.model)
    if model_id is None:
        raise ValueError(f"model tidak dikenal di cv_models: {p.model}")
    ctx.db.upsert("occupancy", {
        "room_id": ctx.db.room_id(), "model_id": model_id,
        "detected_at": p.ts.isoformat(), "person_count": p.count, "occupied": p.occupied,
        "avg_confidence": p.avg_conf, "inference_fps": p.fps, "processing_ms": p.proc_ms,
    }, "room_id,detected_at")
