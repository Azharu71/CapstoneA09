_last_online: dict[str, bool] = {}


def handle(ctx, node, text: str, retained: bool = False):
    text = text.strip().lower()
    if text not in ("online", "offline"):
        raise ValueError(f"status tidak valid: {text!r}")

    is_online = text == "online"

    # Abaikan jika status online/offline node ini sama persis dengan sebelumnya
    if _last_online.get(node) == is_online:
        return

    # Pesan retained adalah KENANGAN lama broker (mis. dikirim ulang saat bridge restart):
    # boleh mengubah penanda online/offline, tetapi TIDAK boleh menyegarkan last_seen.
    ctx.db.set_node(node, is_online, touch=not retained)
    _last_online[node] = is_online
