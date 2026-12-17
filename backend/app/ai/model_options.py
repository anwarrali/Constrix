from __future__ import annotations

import logging
from typing import Any

from openai import BadRequestError

from app.core.config import settings

logger = logging.getLogger(__name__)

_UNSUPPORTED: set[tuple[str, str]] = set()


def parse_fast(client: Any, *, model: str, **kwargs: Any) -> Any:
    effort = (settings.OPENAI_ANALYSIS_REASONING_EFFORT or "").strip().lower()
    if effort and (model, effort) not in _UNSUPPORTED:
        try:
            return client.responses.parse(model=model, reasoning={"effort": effort}, **kwargs)
        except BadRequestError as exc:
            if "reasoning" not in str(exc).lower() and "effort" not in str(exc).lower():
                raise
            logger.warning("model %s rejected reasoning effort %r; calling without it", model, effort)
            _UNSUPPORTED.add((model, effort))
    return client.responses.parse(model=model, **kwargs)
