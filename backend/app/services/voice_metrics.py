from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from time import perf_counter

logger = logging.getLogger("uvicorn.error").getChild("voice.latency")

TRANSCRIPTION = "transcription"
CONTEXT = "context"
ANALYSIS = "analysis"
DRAFTING = "drafting"
TOTAL = "total"


@dataclass
class VoiceLatency:
    stages: dict[str, int] = field(default_factory=dict)
    _started: float = field(default_factory=perf_counter)

    @contextmanager
    def stage(self, name: str):
        began = perf_counter()
        try:
            yield
        finally:
            elapsed = int((perf_counter() - began) * 1000)
            self.stages[name] = self.stages.get(name, 0) + elapsed

    def finish(self) -> dict[str, int]:
        self.stages[TOTAL] = int((perf_counter() - self._started) * 1000)
        return dict(self.stages)


def record(
    latency: VoiceLatency,
    *,
    command_id,
    project_id,
    language: str | None = None,
    action_count: int | None = None,
) -> dict[str, int]:
    stages = latency.finish()
    try:
        logger.info(
            "voice latency command=%s project=%s language=%s actions=%s %s",
            command_id,
            project_id,
            (language or "auto")[:12],
            action_count if action_count is not None else "-",
            " ".join(f"{name}={value}ms" for name, value in sorted(stages.items())),
        )
    except Exception:  # noqa: BLE001 - instrumentation must not break the request
        logger.debug("voice latency logging failed", exc_info=True)
    return stages
