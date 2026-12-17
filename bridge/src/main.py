"""Entry point bridge: python -m src.main"""
import logging
import queue
import signal
import threading

from . import command_dispatcher
from .config import load
from .db import Database
from .mqtt_client import build_client
from .offline_queue import OfflineQueue
from .router import Context, process

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

log = logging.getLogger("main")
log.setLevel(logging.INFO)


def worker(ctx, inbox, stop):
    while not stop.is_set():
        try:
            topic, payload, retained = inbox.get(timeout=1)
        except queue.Empty:
            continue
        try:
            process(ctx, topic, payload, retained)
        except Exception:  # noqa: BLE001
            log.exception("gagal memproses %s", topic)


def flusher(db, stop):
    while not stop.is_set():
        try:
            if db.q.size():
                n = db.flush_queue()
                if n:
                    log.info("%d data antrean offline terkirim", n)
        except Exception:  # noqa: BLE001
            log.exception("flush antrean gagal")
        stop.wait(15)


def main():
    cfg = load()
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    db = Database(cfg, OfflineQueue(cfg.queue_db))
    db.login_forever(stop)
    inbox: queue.Queue = queue.Queue(maxsize=10_000)
    client = build_client(cfg, inbox)
    client.connect_async(cfg.mqtt_host, cfg.mqtt_port, keepalive=30)
    client.loop_start()

    ctx = Context(db=db, room_code=cfg.room_code)
    threads = [threading.Thread(target=worker, args=(ctx, inbox, stop), name="worker"),
               threading.Thread(target=command_dispatcher.run, args=(cfg, db, client, stop), name="dispatcher"),
               threading.Thread(target=flusher, args=(db, stop), name="flusher")]
    for t in threads:
        t.start()
    log.info("bridge berjalan untuk ruang %s", cfg.room_code)
    stop.wait()
    log.info("menghentikan bridge")
    client.publish(f"classroom/{cfg.room_code}/bridge/status", "offline", qos=1, retain=True).wait_for_publish(2)
    client.loop_stop()
    client.disconnect()
    for t in threads:
        t.join(timeout=5)


if __name__ == "__main__":
    main()
