from __future__ import annotations

import os
import sys
import time

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError


def _describe(error: Exception) -> str:
    message = str(error)
    if "could not translate host name" in message or "Name or service not known" in message:
        return "DNS: the database host name does not resolve (container not attached to the network?)"
    if "the database system is starting up" in message:
        return "the database is still starting up"
    if "Connection refused" in message or "could not connect to server" in message:
        return "the database is not accepting connections yet"
    if "password authentication failed" in message:
        return "authentication failed — credentials are wrong, waiting will not help"
    return message.splitlines()[0]


def main() -> int:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("wait_for_db: DATABASE_URL is not set", file=sys.stderr)
        return 1

    timeout = float(os.getenv("DB_WAIT_TIMEOUT", "60"))
    interval = float(os.getenv("DB_WAIT_INTERVAL", "1"))
    deadline = time.monotonic() + timeout

    engine = create_engine(database_url, connect_args={"connect_timeout": 3}, pool_pre_ping=True)

    attempt = 0
    last_reason = "unknown"
    while time.monotonic() < deadline:
        attempt += 1
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            if attempt > 1:
                print(f"wait_for_db: database ready after {attempt} attempts", flush=True)
            return 0
        except OperationalError as error:
            last_reason = _describe(error)
            if "authentication failed" in last_reason:
                print(f"wait_for_db: {last_reason}", file=sys.stderr, flush=True)
                return 1
        except Exception as error:  # pragma: no cover - defensive
            last_reason = str(error).splitlines()[0]

        print(f"wait_for_db: attempt {attempt} — {last_reason}", flush=True)
        time.sleep(interval)

    print(
        f"wait_for_db: gave up after {timeout:.0f}s — {last_reason}",
        file=sys.stderr,
        flush=True,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
