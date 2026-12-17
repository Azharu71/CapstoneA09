"""Konfigurasi bridge dari variabel lingkungan (.env)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    room_code: str
    mqtt_host: str
    mqtt_port: int
    mqtt_user: str
    mqtt_pass: str
    mqtt_ca: str
    supabase_url: str
    supabase_anon_key: str
    bridge_email: str
    bridge_password: str
    poll_seconds: float
    cmd_max_age_s: int
    ack_timeout_s: int
    queue_db: str
    log_level: str


def _req(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise RuntimeError(f"Variabel lingkungan {name} wajib diisi")
    return v


def load() -> Config:
    load_dotenv()
    return Config(
        room_code=_req("ROOM_ID"),
        mqtt_host=_req("MQTT_HOST"),
        mqtt_port=int(os.environ.get("MQTT_PORT", "8883")),
        mqtt_user=_req("MQTT_USER"),
        mqtt_pass=_req("MQTT_PASS"),
        mqtt_ca=os.environ.get("MQTT_CA", "").strip(),
        supabase_url=_req("SUPABASE_URL"),
        supabase_anon_key=_req("SUPABASE_ANON_KEY"),
        bridge_email=_req("BRIDGE_EMAIL"),
        bridge_password=_req("BRIDGE_PASSWORD"),
        poll_seconds=float(os.environ.get("COMMAND_POLL_SECONDS", "1")),
        cmd_max_age_s=int(os.environ.get("CMD_MAX_AGE_S", "30")),
        ack_timeout_s=int(os.environ.get("ACK_TIMEOUT_S", "15")),
        queue_db=os.environ.get("QUEUE_DB", "./queue.db"),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    )
