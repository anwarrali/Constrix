import threading
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import refresh
from app.core.security import create_refresh_token, hash_token
from app.db.database import SessionLocal
from app.models.enums import UserStatus
from app.models.user import User
from tests.office_roles import with_office_role


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:  # pragma: no cover - only without a database
        session.close()
        pytest.skip("database is not reachable")
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def _purge(user_id, token_hashes):
    session = SessionLocal()
    try:
        session.rollback()
        session.execute(text("DELETE FROM revoked_tokens WHERE token_hash = ANY(:hashes)"),
                        {"hashes": list(token_hashes)})
        session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
        session.commit()
    finally:
        session.close()


@pytest.fixture()
def user(db):
    suffix = uuid.uuid4().hex[:10]
    person = with_office_role(db, User(
        full_name="Refresh Race User", email=f"refresh-race-{suffix}@example.com",
        hashed_password="x", status=UserStatus.ACTIVE,
    ), "engineer")
    db.add(person)
    db.commit()
    db.refresh(person)
    return person


def test_two_concurrent_refreshes_of_the_same_token_never_500(user):
    token = create_refresh_token(data={"sub": str(user.id)})
    barrier = threading.Barrier(2)
    results: list[tuple[str, object]] = []
    lock = threading.Lock()

    def attempt():
        session = SessionLocal()
        try:
            barrier.wait(timeout=5)
            try:
                result = refresh({"refresh_token": token}, db=session)
                with lock:
                    results.append(("ok", result))
            except HTTPException as exc:
                with lock:
                    results.append(("http_exception", exc))
        except Exception as exc:  # noqa: BLE001 - this is exactly what must not happen
            with lock:
                results.append(("unhandled", exc))
        finally:
            session.close()

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    try:
        assert len(results) == 2, f"expected both threads to finish, got {results}"

        unhandled = [item for kind, item in results if kind == "unhandled"]
        assert not unhandled, f"refresh() raised unhandled exception(s) under a race: {unhandled}"

        outcomes = [kind for kind, _ in results]
        assert outcomes.count("ok") == 1, f"expected exactly one winner, got: {results}"
        for kind, item in results:
            if kind == "http_exception":
                assert item.status_code == 401, f"expected a clean 401 for the losing request, got {item.status_code}"
    finally:
        issued_hashes = {hash_token(token)}
        for kind, item in results:
            if kind == "ok" and item.get("refresh_token"):
                issued_hashes.add(hash_token(item["refresh_token"]))
        _purge(user.id, issued_hashes)
