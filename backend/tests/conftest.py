import pytest

from app.core.config import settings

settings.AI_REASONING_AGENT_ENABLED = False
settings.AGENT_AUTO_ANALYSIS_ENABLED = False
settings.DOMAIN_EVENT_WORKER_ENABLED = False


@pytest.fixture(autouse=True, scope="session")
def _no_reasoning_model_calls():
    from app.services.agents import intelligence

    def refuse():
        raise intelligence.ReasoningUnavailable("tests never call the model provider")

    previous = intelligence.client_factory
    intelligence.client_factory = refuse
    yield
    intelligence.client_factory = previous


@pytest.fixture(autouse=True, scope="session")
def _deterministic_voice_replies():
    previous = settings.VOICE_NATURAL_RESPONSES_ENABLED
    settings.VOICE_NATURAL_RESPONSES_ENABLED = False
    yield
    settings.VOICE_NATURAL_RESPONSES_ENABLED = previous


@pytest.fixture(autouse=True, scope="session")
def _no_outbound_push():
    previous = settings.PUSH_ENABLED
    settings.PUSH_ENABLED = False
    yield
    settings.PUSH_ENABLED = previous


@pytest.fixture(autouse=True, scope="session")
def _step_up_as_in_production():
    previous = settings.STEP_UP_PERMISSION_EDIT_BYPASS
    settings.STEP_UP_PERMISSION_EDIT_BYPASS = False
    yield
    settings.STEP_UP_PERMISSION_EDIT_BYPASS = previous


@pytest.fixture(scope="session")
def fresh_template():
    from tests.isolated_databases import migrated_template

    with migrated_template("cps_fresh_template", "head") as name:
        yield name


@pytest.fixture(scope="session")
def legacy_template():
    from tests.isolated_databases import PRE_CONTRACT, migrated_template

    with migrated_template("cps_legacy_template", PRE_CONTRACT) as name:
        yield name


@pytest.fixture()
def fresh_db(fresh_template):
    from tests.isolated_databases import copy_of

    with copy_of(fresh_template, "cps_fresh") as (session, _url):
        yield session


@pytest.fixture()
def legacy_db(legacy_template):
    from tests.isolated_databases import copy_of

    with copy_of(legacy_template, "cps_legacy") as pair:
        yield pair


@pytest.fixture(autouse=True, scope="session")
def _private_job_queue():
    from uuid import uuid4

    from sqlalchemy import text

    from app.db.database import SessionLocal

    previous = settings.JOB_QUEUE, settings.JOB_RUNNER_EMBEDDED
    settings.JOB_QUEUE = f"test-{uuid4().hex[:12]}"
    settings.JOB_RUNNER_EMBEDDED = False
    yield settings.JOB_QUEUE
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM background_jobs WHERE queue = :queue"), {"queue": settings.JOB_QUEUE})
        db.commit()
    except Exception:  # pragma: no cover - a database that went away mid-run
        db.rollback()
    finally:
        db.close()
    settings.JOB_QUEUE, settings.JOB_RUNNER_EMBEDDED = previous
