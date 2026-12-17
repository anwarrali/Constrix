from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import Field

from app.models.enums import DevicePlatform
from app.schemas.user import CamelModel


class DeviceTokenRegister(CamelModel):
    token: str = Field(min_length=10, max_length=512)
    platform: DevicePlatform
    device_id: Optional[str] = Field(default=None, max_length=200)
    device_name: Optional[str] = Field(default=None, max_length=200)
    app_version: Optional[str] = Field(default=None, max_length=50)


class DeviceTokenOut(CamelModel):
    id: UUID
    platform: DevicePlatform
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    app_version: Optional[str] = None
    is_active: bool
    last_used_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DeviceTokenUnregister(CamelModel):
    token: Optional[str] = Field(default=None, max_length=512)
    device_id: Optional[str] = Field(default=None, max_length=200)
