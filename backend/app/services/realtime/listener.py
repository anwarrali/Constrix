from __future__ import annotations

import asyncio
import json
import logging
import select
import threading
import time
from typing import Callable

import psycopg2
import psycopg2.extensions

from app.core.config import settings
from app.services.realtime.publisher import CHANNEL, RealtimeEvent

logger = logging.getLogger("uvicorn.error").getChild("realtime.listener")

_POLL_TIMEOUT_SECONDS = 5.0

_RECONNECT_MIN_SECONDS = 1.0
_RECONNECT_MAX_SECONDS = 30.0


class RealtimeListener:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._connection = None
        self._handlers: set[Callable[[RealtimeEvent], None]] = set()
        self._handlers_lock = threading.Lock()
        self._connected = threading.Event()
        self._last_error: str | None = None


    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        if not settings.REALTIME_ENABLED:
            logger.info("realtime disabled by configuration; not listening")
            return
        if self._thread and self._thread.is_alive():
            return
        self._loop = loop
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="realtime-listener", daemon=True
        )
        self._thread.start()
        logger.info("realtime listener started (channel=%s)", CHANNEL)

    def stop(self) -> None:
        self._stop.set()
        connection = self._connection
        if connection is not None:
            try:
                connection.close()
            except Exception:  # pragma: no cover - already closing
                pass
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=5.0)
        self._thread = None
        self._connected.clear()
        logger.info("realtime listener stopped")

    @property
    def is_connected(self) -> bool:
        return self._connected.is_set()

    @property
    def last_error(self) -> str | None:
        return self._last_error


    def add_handler(self, handler: Callable[[RealtimeEvent], None]) -> None:
        with self._handlers_lock:
            self._handlers.add(handler)

    def remove_handler(self, handler: Callable[[RealtimeEvent], None]) -> None:
        with self._handlers_lock:
            self._handlers.discard(handler)

    @property
    def handler_count(self) -> int:
        with self._handlers_lock:
            return len(self._handlers)


    def _run(self) -> None:
        delay = _RECONNECT_MIN_SECONDS
        while not self._stop.is_set():
            try:
                self._listen_forever()
                delay = _RECONNECT_MIN_SECONDS
            except Exception as error:
                if self._stop.is_set():
                    break
                self._connected.clear()
                self._last_error = str(error)
                logger.warning(
                    "realtime listener lost its connection (%s); retrying in %.0fs",
                    error, delay,
                )
                self._stop.wait(delay)
                delay = min(delay * 2, _RECONNECT_MAX_SECONDS)
        self._connected.clear()

    def _listen_forever(self) -> None:
        connection = psycopg2.connect(settings.DATABASE_URL)
        connection.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)
        self._connection = connection
        try:
            with connection.cursor() as cursor:
                cursor.execute(f"LISTEN {CHANNEL};")
            self._connected.set()
            self._last_error = None
            logger.info("realtime listener connected")

            while not self._stop.is_set():
                if select.select([connection], [], [], _POLL_TIMEOUT_SECONDS) == ([], [], []):
                    continue
                connection.poll()
                while connection.notifies:
                    notify = connection.notifies.pop(0)
                    self._dispatch(notify.payload)
        finally:
            self._connected.clear()
            self._connection = None
            try:
                connection.close()
            except Exception:  # pragma: no cover
                pass

    def _dispatch(self, payload: str) -> None:
        try:
            event = RealtimeEvent.from_payload(json.loads(payload))
        except (ValueError, KeyError, TypeError):
            logger.warning("discarding malformed realtime payload")
            return

        loop = self._loop
        if loop is None or loop.is_closed():
            return
        with self._handlers_lock:
            handlers = list(self._handlers)
        for handler in handlers:
            try:
                loop.call_soon_threadsafe(handler, event)
            except RuntimeError:  # pragma: no cover - loop shutting down
                pass


_listener = RealtimeListener()


def get_listener() -> RealtimeListener:
    return _listener
