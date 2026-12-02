"""Transaction, delivery, recovery and isolation contracts for the outbox."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.agent_run import AgentRun
from app.models.ai_governance import DomainEvent
from app.models.company import Company
from app.models.domain_event_delivery import DomainEventDelivery
from app.models.enums import ProjectStatus, TaskStatus, UserStatus
from app.models.ifc import AIInsight
from app.models.project import Project, ProjectMember
from app.models.task import Task, TaskComment
from app.models.user import User
from app.services import rbac
from app.services.domain_event_dispatcher import emit_domain_event
from app.services.domain_event_handlers import HandlerSpec, PermanentHandlerError
from app.services.domain_event_worker import (
    COMPLETED,
    DEAD_LETTER,
    RETRY,
    RUNNING,
    DomainEventWorker,
    WorkerInterrupted,
    queue_health,
    retry_dead_letter,
)


@pytest.fixture()
def world(fresh_db):
    db = fresh_db
    suffix = uuid4().hex[:10]
    rbac.seed_disciplines(db)
    roles = rbac.seed_roles(db)
    manager_role = roles["project_manager"]
    office = Company(
        name=f"Outbox Office {suffix}", kind="CONSULTING_OFFICE", is_active=True,
    )
    db.add(office)
    db.flush()
    manager = User(
        full_name=f"Outbox Manager {suffix}",
        email=f"outbox.manager.{suffix}@example.com",
        hashed_password="x",
        status=UserStatus.ACTIVE,
        company_id=office.id,
        org_role_id=manager_role.id,
        is_internal=True,
    )
    db.add(manager)
    db.flush()
    project = Project(
        name=f"Outbox Project {suffix}",
        status=ProjectStatus.ACTIVE,
        company_id=office.id,
        project_manager_id=manager.id,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMember(
        project_id=project.id,
        user_id=manager.id,
        project_role_id=manager_role.id,
        is_active=True,
    ))
    task = Task(
        project_id=project.id,
        task_code=f"OB-{suffix[:6].upper()}",
        name="Outbox task",
        status=TaskStatus.IN_PROGRESS,
        progress_percentage=10,
        created_by_id=manager.id,
    )
    db.add(task)
    db.commit()
    return {
        "db": db,
        "office": office,
        "manager": manager,
        "project": project,
        "task": task,
    }


def _sessions(db):
    return sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)


def _emit(db, world, *, key: str | None = None) -> DomainEvent:
    return emit_domain_event(
        db,
        project_id=world["project"].id,
        event_type="TASK_UPDATED",
        entity_type="TASK",
        entity_id=world["task"].id,
        actor_user_id=world["manager"].id,
        payload={"taskCode": world["task"].task_code, "status": world["task"].status.value},
        correlation_id=f"task:{world['task'].id}",
        idempotency_key=key,
    )


def _idempotent_effect(db, event, _envelope):
    marker = f"domain-event:{event.id}"
    exists = db.query(TaskComment).filter(
        TaskComment.task_id == event.entity_id,
        TaskComment.content == marker,
    ).first()
    if exists is None:
        db.add(TaskComment(
            task_id=event.entity_id,
            author_id=event.actor_user_id,
            content=marker,
        ))


def _handler(function=_idempotent_effect, *, name="test_task_effect", version=1):
    return HandlerSpec(
        name=name,
        version=version,
        event_types=frozenset({"TASK_UPDATED"}),
        function=function,
    )


def _comments(db, event):
    db.expire_all()
    return db.query(TaskComment).filter(
        TaskComment.task_id == event.entity_id,
        TaskComment.content == f"domain-event:{event.id}",
    ).count()


def test_emit_only_flushes_and_rollback_leaves_no_event(world):
    db = world["db"]
    event = _emit(db, world)
    event_id = event.id
    assert event.status == "PENDING"
    assert db.get(DomainEvent, event_id) is event
    db.rollback()
    with _sessions(db)() as observer:
        assert observer.get(DomainEvent, event_id) is None


def test_emit_does_not_prematurely_commit_the_caller_transaction(world):
    db = world["db"]
    world["task"].name = "uncommitted task name"
    event = _emit(db, world)
    with _sessions(db)() as observer:
        assert observer.get(DomainEvent, event.id) is None
        assert observer.get(Task, world["task"].id).name != "uncommitted task name"
    db.rollback()


def test_commit_makes_event_claimable_and_effect_is_idempotent(world):
    db = world["db"]
    event = _emit(db, world)
    db.commit()
    worker = DomainEventWorker(
        session_factory=_sessions(db), handlers=(_handler(),), worker_id="worker-a",
    )
    report = worker.run_tick()
    assert report.claimed == 1
    assert report.completed == 1
    assert _comments(db, event) == 1
    assert worker.run_tick().claimed == 0
    assert _comments(db, event) == 1
    db.expire_all()
    assert db.get(DomainEvent, event.id).status == COMPLETED


def test_downstream_failure_cannot_rollback_primary_change(world):
    db = world["db"]
    world["task"].name = "primary change committed"
    event = _emit(db, world)
    db.commit()

    def fail(_db, _event, _envelope):
        raise RuntimeError("synthetic transient failure")

    report = DomainEventWorker(
        session_factory=_sessions(db),
        handlers=(_handler(fail),),
        worker_id="worker-fail",
        backoff_base_seconds=1,
    ).run_tick()
    assert report.retried == 1
    db.expire_all()
    assert db.get(Task, world["task"].id).name == "primary change committed"
    delivery = db.query(DomainEventDelivery).filter_by(event_id=event.id).one()
    assert delivery.status == RETRY
    assert delivery.next_attempt_at > datetime.now(timezone.utc)


def test_crash_after_effect_flush_recovers_expired_lease_without_duplicate(world):
    db = world["db"]
    event = _emit(db, world)
    db.commit()

    def crash(_db, _delivery):
        raise WorkerInterrupted("fault injected after effect flush")

    crashing = DomainEventWorker(
        session_factory=_sessions(db),
        handlers=(_handler(),),
        worker_id="worker-crashed",
        lease_seconds=60,
        after_handler=crash,
    )
    with pytest.raises(WorkerInterrupted):
        crashing.run_tick()
    db.expire_all()
    delivery = db.query(DomainEventDelivery).filter_by(event_id=event.id).one()
    assert delivery.status == RUNNING
    assert _comments(db, event) == 0

    delivery.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    recovered = DomainEventWorker(
        session_factory=_sessions(db),
        handlers=(_handler(),),
        worker_id="worker-recovery",
    ).run_tick()
    assert recovered.recovered_leases == 1
    assert recovered.completed == 1
    assert _comments(db, event) == 1
    db.expire_all()
    assert db.query(DomainEventDelivery).filter_by(event_id=event.id).one().lease_recovery_count == 1


def test_transient_failure_backs_off_then_dead_letters_at_bound(world):
    db = world["db"]
    event = _emit(db, world)
    db.commit()

    def fail(_db, _event, _envelope):
        raise RuntimeError("repeatable synthetic failure")

    worker = DomainEventWorker(
        session_factory=_sessions(db),
        handlers=(_handler(fail),),
        worker_id="worker-retry",
        max_attempts=2,
        backoff_base_seconds=1,
    )
    assert worker.run_tick().retried == 1
    delivery = db.query(DomainEventDelivery).filter_by(event_id=event.id).one()
    first_retry = delivery.next_attempt_at
    assert first_retry is not None
    delivery.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert worker.run_tick().dead_lettered == 1
    db.expire_all()
    delivery = db.query(DomainEventDelivery).filter_by(event_id=event.id).one()
    assert delivery.status == DEAD_LETTER
    assert delivery.attempt_count == 2
    assert delivery.last_error_code == "RuntimeError"
    assert "synthetic" not in (delivery.last_error_detail or "")


def test_permanent_failure_dead_letters_without_wasting_retries(world):
    db = world["db"]
    event = _emit(db, world)
    db.commit()

    def reject(_db, _event, _envelope):
        raise PermanentHandlerError("invalid test envelope")

    report = DomainEventWorker(
        session_factory=_sessions(db), handlers=(_handler(reject),),
        worker_id="worker-permanent",
    ).run_tick()
    assert report.dead_lettered == 1
    delivery = db.query(DomainEventDelivery).filter_by(event_id=event.id).one()
    assert delivery.status == DEAD_LETTER
    assert delivery.attempt_count == 1


def test_duplicate_event_and_delivery_are_prevented(world):
    db = world["db"]
    key = f"TASK_UPDATED:{world['task'].id}:stable"
    first = _emit(db, world, key=key)
    second = _emit(db, world, key=key)
    assert first.id == second.id
    db.commit()
    worker = DomainEventWorker(
        session_factory=_sessions(db), handlers=(_handler(),), worker_id="worker-dedupe",
    )
    worker.run_tick()
    worker.run_tick()
    assert db.query(DomainEvent).filter_by(
        project_id=world["project"].id, idempotency_key=key,
    ).count() == 1
    assert db.query(DomainEventDelivery).filter_by(event_id=first.id).count() == 1
    assert _comments(db, first) == 1


def test_two_workers_cannot_claim_one_delivery(world):
    db = world["db"]
    _emit(db, world)
    db.commit()
    one = DomainEventWorker(
        session_factory=_sessions(db), handlers=(_handler(),), worker_id="worker-one",
    )
    two = DomainEventWorker(
        session_factory=_sessions(db), handlers=(_handler(),), worker_id="worker-two",
    )
    with _sessions(db)() as materializer:
        one._materialize(materializer)
        materializer.commit()
    first_ids, _ = one._claim()
    second_ids, _ = two._claim()
    assert len(first_ids) == 1
    assert second_ids == []
    one._release_unstarted(first_ids)


def test_deterministic_handler_never_reads_entity_from_another_project(world):
    db = world["db"]
    other = Project(
        name="Other isolated project", status=ProjectStatus.ACTIVE,
        company_id=world["office"].id, project_manager_id=world["manager"].id,
    )
    db.add(other)
    db.flush()
    foreign_task = Task(
        project_id=other.id, task_code="OTHER-1", name="Foreign task",
        status=TaskStatus.BACKLOG, progress_percentage=25,
        created_by_id=world["manager"].id,
    )
    db.add(foreign_task)
    db.flush()
    event = emit_domain_event(
        db,
        project_id=world["project"].id,
        event_type="TASK_UPDATED",
        entity_type="TASK",
        entity_id=foreign_task.id,
        actor_user_id=world["manager"].id,
        payload={},
    )
    db.commit()
    from app.services.domain_event_handlers import HANDLERS

    DomainEventWorker(
        session_factory=_sessions(db), handlers=(HANDLERS[0],), worker_id="worker-isolation",
    ).run_tick()
    assert db.query(AIInsight).filter(
        AIInsight.project_id == world["project"].id,
        AIInsight.source_engine == "DOMAIN_EVENT_RULES_V1",
    ).count() == 0
    assert db.query(DomainEventDelivery).filter_by(event_id=event.id).one().status == COMPLETED


def test_automatic_handler_skips_without_accountable_authority(world, monkeypatch):
    db = world["db"]
    monkeypatch.setattr(settings, "AGENT_AUTO_ANALYSIS_ENABLED", True)
    world["project"].project_manager_id = None
    event = _emit(db, world)
    db.commit()
    report = DomainEventWorker(
        session_factory=_sessions(db), worker_id="worker-no-authority",
    ).run_tick()
    assert report.completed == 2
    assert db.query(AgentRun).filter(AgentRun.project_id == world["project"].id).count() == 0
    assert db.query(DomainEventDelivery).filter_by(event_id=event.id).count() == 2


def test_dead_letter_operator_retry_is_project_scoped_and_safe(world):
    db = world["db"]
    event = _emit(db, world)
    db.commit()

    def reject(_db, _event, _envelope):
        raise PermanentHandlerError("reject once")

    failed_spec = _handler(reject)
    DomainEventWorker(
        session_factory=_sessions(db), handlers=(failed_spec,), worker_id="worker-dead",
    ).run_tick()
    delivery = db.query(DomainEventDelivery).filter_by(event_id=event.id).one()
    with pytest.raises(LookupError):
        retry_dead_letter(
            db,
            project_id=uuid4(),
            delivery_id=delivery.id,
            handlers=(failed_spec,),
        )
    retry_dead_letter(
        db,
        project_id=world["project"].id,
        delivery_id=delivery.id,
        handlers=(failed_spec,),
    )
    db.commit()
    assert delivery.status == RETRY
    assert delivery.attempt_count == 0

    successful_spec = _handler()
    assert DomainEventWorker(
        session_factory=_sessions(db), handlers=(successful_spec,), worker_id="worker-retried",
    ).run_tick().completed == 1
    assert _comments(db, event) == 1


def test_queue_health_reports_counts_delay_duration_and_recovery(world):
    db = world["db"]
    _emit(db, world)
    db.commit()
    DomainEventWorker(
        session_factory=_sessions(db), handlers=(_handler(),), worker_id="worker-metrics",
    ).run_tick()
    metrics = queue_health(db, project_id=world["project"].id)
    assert metrics["completed"] == 1
    assert metrics["successes"] == 1
    assert metrics["deadLetter"] == 0
    assert metrics["averageHandlerDurationMs"] is not None
    assert metrics["queueDelaySeconds"] == 0.0


# ---------------------------------------------------------------------------
# Agent delivery guarantees, ported from the Phase 2A job-runner tests when the
# outbox worker replaced `agents.handle_event`. Same promises, new mechanism.
# ---------------------------------------------------------------------------

def _agents_delivery(db, event_id):
    db.expire_all()
    return db.query(DomainEventDelivery).filter_by(
        event_id=event_id, handler_name="automatic_project_agents").one()


def _agent_runs(db, event_id):
    db.expire_all()
    return db.query(AgentRun).filter(AgentRun.trigger_event_id == event_id).count()


def _tick(db, name):
    return DomainEventWorker(session_factory=_sessions(db), worker_id=name).run_tick()


def _make_due(db, delivery):
    db.query(DomainEventDelivery).filter_by(id=delivery.id).update(
        {"next_attempt_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
    db.commit()


def test_cooldown_defers_a_trailing_event_then_analyses_it(world, monkeypatch):
    db = world["db"]
    monkeypatch.setattr(settings, "AGENT_AUTO_ANALYSIS_ENABLED", True)
    first = _emit(db, world, key="first"); db.commit()
    _tick(db, "cooldown-1")
    assert _agents_delivery(db, first.id).status == COMPLETED
    assert _agent_runs(db, first.id) >= 1

    second = _emit(db, world, key="second"); db.commit()
    _tick(db, "cooldown-2")
    deferred = _agents_delivery(db, second.id)
    # Deferred, not acknowledged and not counted as a failed attempt.
    assert deferred.status == RETRY
    assert deferred.last_error_code == "DEFERRED_COOLDOWN"
    assert deferred.attempt_count == 0
    assert deferred.next_attempt_at > datetime.now(timezone.utc)
    assert _agent_runs(db, second.id) == 0

    db.query(AgentRun).filter(AgentRun.project_id == world["project"].id).update(
        {"created_at": datetime.now(timezone.utc) - timedelta(minutes=11)})
    _make_due(db, deferred)
    _tick(db, "cooldown-3")
    assert _agents_delivery(db, second.id).status == COMPLETED
    assert _agent_runs(db, second.id) >= 1


def test_failed_agent_retries_the_delivery_instead_of_completing(world, monkeypatch):
    from dataclasses import replace
    from app.services.agents.registry import BY_NAME
    db = world["db"]
    monkeypatch.setattr(settings, "AGENT_AUTO_ANALYSIS_ENABLED", True)
    original = BY_NAME["schedule_risk_agent"]

    def broken(context):
        raise RuntimeError("fixture analyzer failure")

    monkeypatch.setitem(BY_NAME, "schedule_risk_agent", replace(original, analyzer=broken))
    event = _emit(db, world); db.commit()
    _tick(db, "failed-agent-1")
    failed = _agents_delivery(db, event.id)
    assert failed.status == RETRY and failed.attempt_count == 1

    monkeypatch.setitem(BY_NAME, "schedule_risk_agent", original)
    _make_due(db, failed)
    _tick(db, "failed-agent-2")
    assert _agents_delivery(db, event.id).status == COMPLETED


def test_notification_failure_rolls_back_the_whole_agent_publication(world, monkeypatch):
    from app.services.agents import event_subscriber
    db = world["db"]
    monkeypatch.setattr(settings, "AGENT_AUTO_ANALYSIS_ENABLED", True)
    event = _emit(db, world); db.commit()
    original = event_subscriber.notify_for_findings

    def crash(*args, **kwargs):
        raise RuntimeError("publication interrupted")

    monkeypatch.setattr(event_subscriber, "notify_for_findings", crash)
    _tick(db, "publish-1")
    assert _agents_delivery(db, event.id).status == RETRY
    assert _agent_runs(db, event.id) == 0  # nothing half-published

    monkeypatch.setattr(event_subscriber, "notify_for_findings", original)
    _make_due(db, _agents_delivery(db, event.id))
    _tick(db, "publish-2")
    assert _agents_delivery(db, event.id).status == COMPLETED
    assert _agent_runs(db, event.id) >= 1


def test_run_record_failure_is_retried_atomically(world, monkeypatch):
    from sqlalchemy import event as sql_event
    from sqlalchemy.orm import Session
    db = world["db"]
    monkeypatch.setattr(settings, "AGENT_AUTO_ANALYSIS_ENABLED", True)
    event = _emit(db, world); db.commit()

    def reject_record(session, *args):
        if session.info.get("agent_event_transaction") and any(
                isinstance(item, AgentRun) for item in session.new):
            raise RuntimeError("run record publication failed")

    sql_event.listen(Session, "before_flush", reject_record)
    try:
        _tick(db, "record-1")
    finally:
        sql_event.remove(Session, "before_flush", reject_record)
    assert _agents_delivery(db, event.id).status == RETRY
    assert _agent_runs(db, event.id) == 0
    _make_due(db, _agents_delivery(db, event.id))
    _tick(db, "record-2")
    assert _agents_delivery(db, event.id).status == COMPLETED


def test_duplicate_and_out_of_order_events_keep_one_current_condition(world):
    db = world["db"]
    task = world["task"]
    task.status = TaskStatus.TODO
    task.progress_percentage = 20
    db.commit()
    first = _emit(db, world, key="same-input"); db.commit()
    assert _emit(db, world, key="same-input").id == first.id
    db.commit()
    second = _emit(db, world, key="new-input"); db.commit()
    _tick(db, "conditions")
    db.expire_all()
    values = db.query(AIInsight).filter(
        AIInsight.project_id == world["project"].id,
        AIInsight.insight_type == "PROGRESS_STATUS_CONFLICT",
    ).all()
    assert len(values) == 1
    assert set(values[0].evidence_json["eventIds"]) == {str(first.id), str(second.id)}
