_last_state: dict[str, dict] = {}


def _save(ctx, key, p):
    data = p.model_dump(mode="json")
    clean_value = {k: v for k, v in data.items() if k != "ts"}

    # Abaikan jika status pintu/lampu/AC tidak berubah
    if _last_state.get(key) == clean_value:
        return

    ctx.db.set_device_state(key, data)
    _last_state[key] = clean_value


def door(ctx, node, p):
    _save(ctx, "door", p)


def light(ctx, node, p):
    _save(ctx, "light", p)


def ac(ctx, node, p):
    _save(ctx, "ac", p)
