"""Klien paho-mqtt 2.x: TLS, sesi persisten, LWT. on_message hanya mengisi antrean (tidak memblokir)."""
import logging
import queue
import ssl

import paho.mqtt.client as mqtt

log = logging.getLogger("mqtt")


def build_client(cfg, inbox: queue.Queue) -> mqtt.Client:
    base = f"classroom/{cfg.room_code}"
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                    client_id=f"bridge-{cfg.room_code}", clean_session=False)
    c.username_pw_set(cfg.mqtt_user, cfg.mqtt_pass)
    # MQTT_CA kosong = pakai CA sistem (broker cloud dengan sertifikat publik)
    c.tls_set(ca_certs=cfg.mqtt_ca or None, cert_reqs=ssl.CERT_REQUIRED)
    c.will_set(f"{base}/bridge/status", "offline", qos=1, retain=True)
    c.reconnect_delay_set(min_delay=1, max_delay=30)

    subs = [(f"{base}/node1cv/occupancy", 1), (f"{base}/node1ir/env", 1),
            (f"{base}/node1ir/ac/state", 1), (f"{base}/node2/door/state", 1),
            (f"{base}/node2/light/state", 1), (f"{base}/node3/power", 1),
            (f"{base}/+/status", 1), (f"{base}/+/ack", 1)]

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("koneksi broker gagal: %s", reason_code)
            return
        log.info("terhubung ke broker (session_present=%s)", flags.session_present)
        client.publish(f"{base}/bridge/status", "online", qos=1, retain=True)
        client.subscribe(subs)  # di dalam on_connect agar pulih otomatis setelah reconnect

    def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
        log.warning("terputus dari broker: %s (paho akan menyambung ulang)", reason_code)

    def on_message(client, userdata, msg):
        try:
            inbox.put_nowait((msg.topic, msg.payload, bool(msg.retain)))
        except queue.Full:
            log.error("antrean masuk penuh, pesan dibuang: %s", msg.topic)

    c.on_connect, c.on_disconnect, c.on_message = on_connect, on_disconnect, on_message
    return c
