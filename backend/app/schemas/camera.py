from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CameraBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    location: str | None = None
    source: str = Field(min_length=1, max_length=512)
    is_active: bool = True


class CameraCreate(CameraBase):
    pass


class CameraUpdate(BaseModel):
    name: str | None = None
    location: str | None = None
    source: str | None = None
    is_active: bool | None = None


class CameraRead(CameraBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


class FeedStatusUpdate(BaseModel):
    """Reported by the detector when a camera opens, drops or cannot be read."""

    available: bool
    message: str | None = Field(default=None, max_length=500)
