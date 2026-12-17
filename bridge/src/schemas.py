"""Model validasi payload MQTT (pydantic). Rentang nilai selaras dengan CHECK di database."""
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class OccupancyPayload(_Base):
    ts: AwareDatetime
    count: int = Field(ge=0, le=500)
    occupied: bool
    avg_conf: float | None = Field(default=None, ge=0, le=1)
    fps: float | None = Field(default=None, ge=0)
    proc_ms: float | None = Field(default=None, ge=0)
    model: str = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _konsisten(self):
        if self.occupied != (self.count > 0):
            raise ValueError("occupied tidak konsisten dengan count")
        return self


class EnvPayload(_Base):
    ts: AwareDatetime
    temp: float = Field(ge=-40, le=125)
    rh: float | None = Field(default=None, ge=0, le=100)


class EnvLegacy(_Base):
    """Format lama Node 1 IR: topik node1ir/data, field temperature, TANPA ts.
    Waktu diisi saat pesan diterima. Disarankan pindah ke format kontrak (node1ir/env dengan ts)."""
    temperature: float = Field(ge=-40, le=125)
    humidity: float | None = Field(default=None, ge=0, le=100)


class PowerPayload(_Base):
    ts: AwareDatetime
    voltage: float = Field(ge=0, le=300)
    current: float = Field(ge=0, le=100)
    power: float = Field(ge=0)
    energy: float = Field(ge=0)
    freq: float = Field(ge=40, le=70)
    pf: float | None = Field(default=None, ge=0, le=1)


class DoorState(_Base):
    ts: AwareDatetime
    locked: bool
    door_closed: bool


class LightState(_Base):
    ts: AwareDatetime
    front: bool
    back: bool
    bypass: bool = False
    lux: float | None = Field(default=None, ge=0)


class AcState(_Base):
    ts: AwareDatetime
    power: bool
    setpoint: float | None = Field(default=None, ge=16, le=30)


class AckPayload(_Base):
    cmd_id: int = Field(gt=0)
    ok: bool
    ts: AwareDatetime | None = None
