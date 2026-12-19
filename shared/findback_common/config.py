"""Central configuration. Every service reads the same environment variables
(see .env). Values are validated by pydantic at start-up, so a typo
in .env fails fast instead of failing at 3 a.m."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# repo root = folder that contains shared/ (works from any working directory)
ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # --- infrastructure
    database_url: str = "postgresql+psycopg://findback:findback@localhost:5433/findback"
    redis_url: str = "redis://localhost:6379/0"
    recognition_url: str = "http://127.0.0.1:8001"   # not "localhost": on Windows it tries IPv6 first (+2 s)
    data_dir: Path = Path("./data")
    models_dir: Path = Path("./models")

    # --- models
    detector_model: str = "face_detection_yunet_2023mar.onnx"
    recognizer_model: str = "face_recognition_sface_2021dec.onnx"
    arcface_model: str = "w600k_r50.onnx"
    recognizer: str = "sface"       
    det_score_threshold: float = 0.8
    min_face_size: int = 40          # px, smaller faces give unreliable embeddings

    # --- matching / decision
    match_threshold: float = 0.40    # cosine similarity (OpenCV reference for SFace: 0.363)
    vote_window_s: float = 3.0       # look at the last N seconds of a track
    vote_min_hits: int = 3           # need K frames agreeing before an alert
    alert_cooldown_s: float = 60.0   # same person + same camera -> 1 alert per minute

    # --- camera worker
    camera_code: str = "CAM01"
    source: str = "0"                # webcam index, file path, rtsp:// or http:// url
    process_fps: float = 5.0         # frames ANALYSED per second (per live camera: a maximum, the CPU decides)
    live_fps: float = 15.0           # frames per second SHOWN in the dashboard live view
    live_analysis_fps: float = 8.0   # max frames ANALYSED per second per live camera (the CPU decides the real rate)
    video_start_time: str | None = None  # ISO time a recorded video started
    loop_video: bool = False
    person_model: str = "yolox_nano.onnx"   # whole-body boxes in the live view ("" = off)

    # --- api / security
    jwt_secret: str = "change-me-in-.env"
    jwt_expire_minutes: int = 480
    admin_email: str = "admin@findback.local"
    admin_password: str = "admin12345"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # --- notifier
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "findback@localhost"

    @field_validator("data_dir", "models_dir")
    @classmethod
    def _absolute(cls, v: Path) -> Path:
        # "./data" always means <project>/data, whichever folder you start a service from
        return v if v.is_absolute() else (ROOT / v).resolve()

    @property
    def snapshots_dir(self) -> Path:
        return self.data_dir / "snapshots"
    @property
    def embedding_dim(self) -> int:
        return 512 if self.recognizer == "arcface" else 128

    @property
    def reference_dir(self) -> Path:
        return self.data_dir / "reference"


@lru_cache
def get_settings() -> Settings:
    return Settings()