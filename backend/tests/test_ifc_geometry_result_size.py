import time

import pytest

from app.services import ifc_geometry_service as geometry


def large_result_worker(result_queue, args):
    bounds = {step: {"min": [0.0, 0.0, 0.0], "max": [1.0, 1.0, 1.0]} for step in range(20000)}
    result_queue.put({"ok": True, "header": {"elementBounds": bounds}})


def dying_worker(result_queue, args):
    raise SystemExit(3)


def slow_worker(result_queue, args):
    time.sleep(30)


def test_a_result_larger_than_the_pipe_buffer_is_collected_promptly(monkeypatch):
    monkeypatch.setattr(geometry, "_geometry_worker", large_result_worker)
    started = time.monotonic()
    header = geometry._build_with_timeout((), timeout_seconds=60)
    assert len(header["elementBounds"]) == 20000
    assert time.monotonic() - started < 30


def test_a_worker_that_dies_is_reported_at_once(monkeypatch):
    monkeypatch.setattr(geometry, "_geometry_worker", dying_worker)
    started = time.monotonic()
    with pytest.raises(RuntimeError, match="exited without a result"):
        geometry._build_with_timeout((), timeout_seconds=60)
    assert time.monotonic() - started < 30


def test_a_worker_still_running_at_the_deadline_is_a_timeout(monkeypatch):
    monkeypatch.setattr(geometry, "_geometry_worker", slow_worker)
    with pytest.raises(TimeoutError):
        geometry._build_with_timeout((), timeout_seconds=3)
