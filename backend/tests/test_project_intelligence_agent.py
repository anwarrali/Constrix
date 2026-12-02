"""The Project Intelligence Agent: an LLM reads the project, software verifies it.

The model is replaced by a fake that answers from the prompt it was actually
sent, so these tests prove the parts that must hold whatever a real model says:
it is given the project's records with references, an invented reference or an
invented quote never reaches a reviewer, a single-source claim cannot pose as a
detected contradiction, a failed model call is reported as "could not analyse",
and a verified finding is stored and routed to the people who must act.
"""

import json
import re
from types import SimpleNamespace

import pytest

from app.models.ifc import AIInsight
from app.models.notification import Notification
from app.services.agents import intelligence, registry
from app.services.agents.contracts import Certainty
from app.services.agents.intelligence import (
    EvidenceRegistry, quote_supported, render_prompt, verify,
)
from app.services.agents.runtime import run_agent
from tests.test_agents_integration import db, world  # noqa: F401  (fixtures)

AGENT = registry.PROJECT_INTELLIGENCE_AGENT.name


# ---------------------------------------------------------------- unit level

def test_quote_must_appear_in_the_cited_record():
    text = 'Task "Pour ground slab"; status=in_progress; progress=20.0%'
    assert quote_supported("status=in_progress", text)
    assert quote_supported("Pour  ground SLAB", text)
    assert not quote_supported("progress=90%", text)            # changed number
    assert not quote_supported("curing compound applied", text)  # never said
    assert not quote_supported("", text)


def _registry():
    reg = EvidenceRegistry()
    reg.add("T", "TASK", "00000000-0000-0000-0000-000000000001", "Pour slab",
            'Task "Pour slab"; status=in_progress; progress=20.0%')
    reg.add("R", "SITE_REPORT", "00000000-0000-0000-0000-000000000002", "Report",
            "Site report dated 2026-11-30; for task [T1]; reported progress=80.0%")
    reg.add("P", "DOCUMENT", "00000000-0000-0000-0000-000000000003", "Spec p.4",
            'From "Spec" page 4: "Slab concrete shall be grade C35 minimum."')
    return reg


def _raw(**overrides):
    base = {
        "category": "PROGRESS_CONTRADICTION", "certainty": "DETECTED", "severity": "HIGH",
        "confidence": 0.99, "title": "Progress mismatch", "description": "d", "reasoning": "r",
        "recommended_action": "a", "potential_impact": "i", "title_ar": "عنوان",
        "description_ar": "وصف", "disciplines": ["Structural"], "stakeholders": ["site engineer"],
        "evidence": [{"ref": "T1", "quote": "progress=20.0%"},
                     {"ref": "R1", "quote": "reported progress=80.0%"}],
    }
    base.update(overrides)
    return base


def test_verified_finding_keeps_evidence_and_caps_confidence():
    finding = verify(_raw(), _registry())
    assert finding is not None
    assert finding.certainty is Certainty.DETECTED
    assert finding.confidence == 0.9  # DETECTED ceiling, not the model's 0.99
    assert {e.source_type for e in finding.evidence} == {"TASK", "SITE_REPORT"}
    assert finding.affected["disciplines"] == ["structural"]
    assert finding.affected["ar"]["title"] == "عنوان"
    assert finding.code == "AI_PROGRESS_CONTRADICTION"


def test_invented_reference_and_invented_quote_are_rejected():
    raw = _raw(evidence=[{"ref": "T99", "quote": "anything"},
                         {"ref": "P1", "quote": "grade C25 is acceptable"}])
    assert verify(raw, _registry()) is None


def test_single_source_cannot_be_a_detected_contradiction():
    raw = _raw(evidence=[{"ref": "P1", "quote": "grade C35 minimum"},
                         {"ref": "T42", "quote": "made up"}])
    finding = verify(raw, _registry())
    assert finding.certainty is Certainty.INFERRED
    assert 0.4 < finding.confidence <= 0.5  # halved for the rejected item, then capped
    assert finding.affected["rejectedEvidence"] == 1


def test_unknown_category_is_rejected():
    assert verify(_raw(category="ASTROLOGY"), _registry()) is None


# ------------------------------------------------------------- integration

class FakeModel:
    """Answers from the prompt it receives, like a model would."""

    def __init__(self, respond):
        self.respond = respond
        self.prompts = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        prompt = kwargs["messages"][1]["content"]
        self.prompts.append(prompt)
        content = json.dumps({"findings": self.respond(prompt)})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _contradiction(prompt):
    # Called for every focused report check and for the project review; only
    # a prompt holding both records can support the contradiction.
    task = re.search(r'\[(T\d+)\] Task "Pour ground slab"', prompt)
    report = re.search(r"\[(R\d+)\] Site report[^\n]*reported progress=80", prompt)
    if not (task and report):
        return []
    task_ref, report_ref = task.group(1), report.group(1)
    return [
        _raw(title="Site reports 80% on a task recorded at 20%",
             evidence=[{"ref": task_ref, "quote": "progress=20.0%"},
                       {"ref": report_ref, "quote": "reported progress=80.0%"},
                       {"ref": "T999", "quote": "invented"}]),
        _raw(category="SAFETY_RISK", title="Hallucinated hazard",
             evidence=[{"ref": "R77", "quote": "scaffold collapsed"}]),
    ]


@pytest.fixture()
def enabled(monkeypatch):
    monkeypatch.setitem(registry.BY_NAME, AGENT, registry.PROJECT_INTELLIGENCE_AGENT)


def test_agent_reads_project_and_stores_only_verified_findings(db, world, enabled, monkeypatch):
    model = FakeModel(_contradiction)
    monkeypatch.setattr(intelligence, "client_factory", lambda: model)

    run = run_agent(db, user=world["manager"], project_id=world["project"].id, name=AGENT)
    db.commit()

    assert run.ok, run.error
    # The project review sees everything; the focused checks see one report each.
    prompt = next(p for p in model.prompts if "## Design changes" in p)
    assert '"Pour ground slab"' in prompt and "Relocate riser shaft" in prompt
    assert "Concrete delivery delayed again" in prompt
    assert len(run.findings) == 1  # the hallucinated hazard is gone
    finding = run.findings[0]
    assert finding.certainty is Certainty.DETECTED
    assert finding.affected["rejectedEvidence"] == 1
    assert str(world["overdue"].id) in finding.related_task_ids

    insight = db.get(AIInsight, run.stored_insight_ids[0])
    assert insight.source_engine == "PROJECT_INTELLIGENCE_AGENT_V1"
    assert insight.evidence_json["certainty"] == "DETECTED"

    # Running again updates the same finding instead of duplicating it.
    again = run_agent(db, user=world["manager"], project_id=world["project"].id, name=AGENT)
    db.commit()
    assert again.stored_insight_ids == run.stored_insight_ids


def test_model_failure_is_reported_as_uncertain_not_as_clean(db, world, enabled, monkeypatch):
    def broken():
        raise RuntimeError("provider down")
    monkeypatch.setattr(intelligence, "client_factory", broken)

    run = run_agent(db, user=world["manager"], project_id=world["project"].id, name=AGENT)
    db.commit()
    assert run.ok
    assert [f.code for f in run.findings] == ["AI_REASONING_UNAVAILABLE"]
    assert run.findings[0].certainty is Certainty.UNCERTAIN


def test_verified_finding_notifies_the_accountable_stakeholders(db, world, enabled, monkeypatch):
    from app.services.agents.event_subscriber import notify_for_findings

    monkeypatch.setattr(intelligence, "client_factory", lambda: FakeModel(_contradiction))
    run = run_agent(db, user=world["manager"], project_id=world["project"].id, name=AGENT)
    sent = notify_for_findings(db, project_id=world["project"].id,
                               report=SimpleNamespace(ran=[run.as_json()]),
                               recipient=world["manager"])
    db.commit()
    assert sent >= 1
    notes = db.query(Notification).filter(
        Notification.related_entity_id == run.stored_insight_ids[0]).all()
    assert world["manager"].id in {n.user_id for n in notes}


def test_prompt_renders_every_section_with_references():
    reg = _registry()
    text = render_prompt(intelligence.Snapshot(reg, "Project X", [], []))
    assert "[T1]" in text and "[R1]" in text and "[P1]" in text
    assert "Already reported" in text


def test_every_agent_subscription_reaches_the_event_worker():
    # Site-report events were once emitted but never delivered to any agent.
    from app.services.domain_event_handlers import AGENT_EVENT_TYPES
    subscribed = {event for agent in registry.RULE_AGENTS + (registry.PROJECT_INTELLIGENCE_AGENT,)
                  for event in agent.subscribes_to}
    assert subscribed <= AGENT_EVENT_TYPES, subscribed - AGENT_EVENT_TYPES


def test_a_restated_problem_updates_the_earlier_finding():
    # The model renamed and re-categorised the same problem on a second run.
    from app.services.agents.intelligence import PriorFinding, match_prior
    first = verify(_raw(), _registry())
    stored = PriorFinding.from_tool({"title": first.title, "affected": first.affected})
    again = verify(_raw(category="SCHEDULE_RISK", title="Schedule does not match field progress"),
                   _registry())
    assert again.identity_key != first.identity_key
    assert match_prior(again, [stored]) == first.identity_key
    unrelated = verify(_raw(title="Concrete grade below specification",
                            evidence=[{"ref": "P1", "quote": "grade C35 minimum"}]), _registry())
    assert match_prior(unrelated, [stored]) is None


def test_each_site_report_gets_its_own_focused_check(db, world, enabled, monkeypatch):
    model = FakeModel(lambda prompt: [])
    monkeypatch.setattr(intelligence, "client_factory", lambda: model)
    run_agent(db, user=world["manager"], project_id=world["project"].id, name=AGENT, persist=False)
    db.rollback()
    focused = [p for p in model.prompts if "## Design changes" not in p]
    # The fixture's three task-linked reports are each checked on their own,
    # with their task beside them.
    assert len(focused) >= 3
    assert all(p.count("Site report") == 1 for p in focused)
    assert all('Task "Pour ground slab"' in p for p in focused)


def test_a_failed_report_check_does_not_sink_the_review(db, world, enabled, monkeypatch):
    def respond(prompt):
        if "## Design changes" not in prompt:
            raise RuntimeError("provider hiccup on one report")
        return _contradiction(prompt)
    monkeypatch.setattr(intelligence, "client_factory", lambda: FakeModel(respond))
    run = run_agent(db, user=world["manager"], project_id=world["project"].id, name=AGENT, persist=False)
    db.rollback()
    assert run.ok and [f.code for f in run.findings] == ["AI_PROGRESS_CONTRADICTION"]


def test_same_statement_cited_with_and_without_its_requirement_is_one_problem():
    from app.services.agents.intelligence import PriorFinding, match_prior
    full = verify(_raw(category="SAFETY_RISK", title="Workers on scaffold without harness",
                       evidence=[{"ref": "R1", "quote": "reported progress=80.0%"},
                                 {"ref": "P1", "quote": "grade C35 minimum"}]), _registry())
    alone = verify(_raw(category="SPEC_NONCOMPLIANCE", title="Potential harness non-compliance",
                        evidence=[{"ref": "R1", "quote": "reported progress=80.0%"}]), _registry())
    stored = PriorFinding(full.identity_key, frozenset(), frozenset(
        f"{e.source_type}:{e.source_id}" for e in full.evidence))
    assert match_prior(alone, [stored]) == full.identity_key
