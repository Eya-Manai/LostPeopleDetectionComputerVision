"""Pydantic models = the public contract of the REST API (shown in /docs)."""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth / users
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    email: str


class UserIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    role: Literal["admin", "operator", "viewer"] = "operator"


class UserOut(ORM):
    id: int
    email: str
    role: str
    authority_id: int | None
    created_at: datetime


# ---------------------------------------------------------------- persons
class PersonIn(BaseModel):
    person_code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{2,31}$", examples=["LOST-0001"])
    category: Literal["missing", "wanted"] = "missing"
    full_name: str | None = None
    birth_year: int | None = Field(None, ge=1900, le=2030)
    reason: str | None = None
    last_seen_place: str | None = None
    notes: str | None = None
    valid_until: date | None = None


class PersonPatch(BaseModel):
    category: Literal["missing", "wanted"] | None = None
    full_name: str | None = None
    birth_year: int | None = None
    reason: str | None = None
    last_seen_place: str | None = None
    notes: str | None = None
    status: Literal["active", "found", "closed"] | None = None
    valid_until: date | None = None


class PhotoOut(ORM):
    id: int
    file_path: str
    quality: float | None
    created_at: datetime


class PersonOut(ORM):
    id: int
    person_code: str
    category: str
    full_name: str | None
    birth_year: int | None
    reason: str | None
    last_seen_place: str | None
    notes: str | None
    status: str
    valid_until: date | None
    consent_path: str | None
    created_at: datetime
    photos: list[PhotoOut] = []


# ---------------------------------------------------------------- cameras
class CameraIn(BaseModel):
    camera_code: str = Field(pattern=r"^[A-Z0-9_-]{2,32}$")
    name: str | None = None
    address: str | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    source_url: str | None = None
    active: bool = True


class CameraOut(ORM):
    id: int
    camera_code: str
    name: str | None
    address: str | None
    lat: float | None
    lon: float | None
    source_url: str | None
    active: bool
    online: bool = False


# ---------------------------------------------------------------- detections
class DetectionOut(BaseModel):
    id: uuid.UUID
    person_id: int
    person_code: str
    full_name: str | None
    category: str
    camera_id: int
    camera_code: str
    camera_name: str | None
    address: str | None
    lat: float | None
    lon: float | None
    score: float
    hits: int
    snapshot_path: str
    face_crop_path: str | None
    reference_photo_path: str | None
    detected_at: datetime
    status: str
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_note: str | None


class ReviewIn(BaseModel):
    status: Literal["confirmed", "rejected"]
    note: str | None = None
    mark_person_found: bool = False


# ---------------------------------------------------------------- search / videos
class SearchHit(BaseModel):
    person_id: int
    person_code: str
    full_name: str | None
    similarity: float
    is_match: bool


class SearchFace(BaseModel):
    bbox: list[int]
    quality: float
    hits: list[SearchHit]


class VideoJob(BaseModel):
    id: str
    filename: str
    camera_code: str
    start_time: str
    status: str
    progress: float = 0
    frames: int = 0
    faces: int = 0