from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum


class DeliveryStatus(str, Enum):
    SENT = "sent"
    INVALID_TOKEN = "invalid_token"
    TRANSIENT_FAILURE = "transient_failure"
    NOT_CONFIGURED = "not_configured"


@dataclass(frozen=True)
class PushResult:
    token: str
    status: DeliveryStatus
    detail: str | None = None

    @property
    def should_deactivate(self) -> bool:
        return self.status is DeliveryStatus.INVALID_TOKEN


@dataclass(frozen=True)
class PushMessage:
    title: str
    body: str
    notification_id: uuid.UUID | None = None
    data: dict[str, str] = field(default_factory=dict)
    click_path: str | None = None
    collapse_key: str | None = None

    def as_data_payload(self) -> dict[str, str]:
        payload = {key: str(value) for key, value in self.data.items() if value is not None}
        if self.notification_id:
            payload["notificationId"] = str(self.notification_id)
        if self.click_path:
            payload["clickPath"] = self.click_path
        return payload


class PushProvider:
    name = "base"

    @property
    def is_configured(self) -> bool:  # pragma: no cover - trivial
        return False

    def send(self, tokens: list[str], message: PushMessage) -> list[PushResult]:
        raise NotImplementedError
