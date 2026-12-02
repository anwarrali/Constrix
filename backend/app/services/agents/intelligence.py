"""The Project Intelligence Agent: a language model reasoning over the whole project.

The five rule agents each look at one slice of the project with fixed rules —
"a report mentions *delay*", "a task is past its end date". They are reliable
and they are blind to anything a rule was not written for: a site report that
says the slab was poured at 40% progress while the task record says 90%; a
report of C25 concrete on a task whose specification passage demands C35; a
design change that moved a wall while the task that builds it carries on.

This agent closes that gap without giving up the platform's guarantees:

1. **It reads only through the tool layer**, with the caller's (or, for an
   automatic run, the project manager's) authority — tasks, site reports,
   issues, design changes, and specification passages retrieved from the
   pgvector index (`retrieve_passages`). Nothing it is not granted, nothing
   the principal could not read.
2. **Every record gets a short reference** (`T3`, `R1`, `P4`…). The model is
   asked to cite references and quote the exact words it relies on.
3. **The answer is verified, not trusted.** A reference the model invents is
   dropped. A quote that does not appear in the cited record is dropped. A
   finding left with no verified evidence is dropped. A "detected" claim that
   rests on a single source is downgraded to "inferred". Confidence is capped
   by the same ceilings every agent obeys.
4. **The output is an ordinary `AgentFinding`**, so it is stored as an
   `AIInsight`, re-authorized per source on every read, routed to the
   stakeholders whose disciplines it concerns, and promoted to a task or issue
   only by a person.

If the model cannot be reached the agent says so with an `UNCERTAIN` finding —
"could not analyse" must never read as "analysed, nothing found".
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field, replace
from datetime import date

from app.core.config import settings
from app.services.agents.contracts import (
    MAX_CONFIDENCE, AgentFinding, Certainty, Evidence,
)

logger = logging.getLogger(__name__)

PROMPT_VERSION = "project-intelligence-v1"

#: Categories the model may use. Fixed so a finding's code is stable across
#: runs (it is part of the finding's identity) and so a reviewer can filter.
CATEGORIES = (
    "SPEC_NONCOMPLIANCE",      # recorded work/material contradicts a specification passage
    "PROGRESS_CONTRADICTION",  # site record and task record disagree
    "SCHEDULE_RISK",           # a reasoned threat to dates (dependencies, delays, resources)
    "QUALITY_RISK",            # workmanship / testing / inspection concern
    "SAFETY_RISK",             # a hazard described in field records
    "DESIGN_COORDINATION",     # design change or document not reflected in work
    "COST_RISK",               # declared or implied cost exposure
    "MISSING_INFORMATION",     # a decision-critical fact is absent
)
SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")

#: How much of each kind of record reaches the model. Bounded so the prompt
#: stays inside a predictable budget on a large project; what was cut is
#: reported as reduced coverage rather than silently dropped.
TASK_LIMIT = 120
TASK_DETAIL_LIMIT = 10
REPORT_DETAIL_LIMIT = 12
PASSAGE_QUERY_LIMIT = 18
PASSAGES_PER_QUERY = 3
TEXT_LIMIT = 500

ACTIVE_STATUSES = {"in_progress", "blocked", "under_review", "rework_required", "todo"}

SYSTEM_PROMPT = f"""You are a senior construction QA/QC and project-controls engineer \
auditing a live construction project for its project manager.

You receive the project's records, each prefixed by a reference in square brackets \
([T1] task, [R1] site report, [I1] issue, [DC1] design change, [D1] document, \
[P1] specification/document passage retrieved from the project's files).

Find real problems that a person must act on, especially ones that only appear when \
two sources are compared:
- recorded work, materials, tests or values that contradict a specification passage;
- site reports that contradict the task record (progress, status, dates, scope);
- schedule risks reasoned from delays, blocked predecessors, weather, resources;
- quality or safety concerns described in field records;
- design changes or documents that are not reflected in the affected work;
- cost exposure; decision-critical information that is missing.

Rules — they are enforced by software and violating them discards the finding:
1. Cite only references that appear in the input. Never invent ids, values or dates.
2. Every evidence item quotes the exact words (verbatim, short) from the cited record.
3. Use certainty "DETECTED" only when at least two cited sources directly contradict \
each other, or a recorded value plainly violates a quoted requirement. Otherwise "INFERRED".
4. Do not report plain overdue/blocked counts or anything listed under \
"Already reported" — other agents cover those. Report only what adds information. \
Items marked [AI] are your own earlier findings: if such a problem still exists, \
report it again with exactly the same title (it updates the existing finding); \
never restate it under a different title or category.
5. Be systematic. Compare every site report with its task and with every passage whose subject it touches (materials, dimensions, tests, safety, sequence); compare every design change with the tasks it affects; check what an equipment or supply problem means for tasks planned in the coming weeks. Report each distinct problem separately, each with its own evidence. Do not pad: if nothing is wrong, return an empty list.
6. confidence is 0..1 and must reflect how sure the evidence makes you. Never report that records agree, match or are consistent, and never report something merely to "monitor": a finding is a problem someone must act on.
7. disciplines: lowercase discipline names the problem concerns (e.g. "structural", \
"architectural", "mep", "electrical", "plumbing", "civil"); empty if project-wide.
8. Write title/description/reasoning/recommended_action in English, and title_ar / \
description_ar as a faithful Arabic translation.
Return at most {{max_findings}} findings."""

RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "project_intelligence_findings",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "findings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "category": {"type": "string", "enum": list(CATEGORIES)},
                            "certainty": {"type": "string", "enum": ["DETECTED", "INFERRED"]},
                            "severity": {"type": "string", "enum": list(SEVERITIES)},
                            "confidence": {"type": "number"},
                            "title": {"type": "string"},
                            "description": {"type": "string"},
                            "reasoning": {"type": "string"},
                            "recommended_action": {"type": "string"},
                            "potential_impact": {"type": "string"},
                            "title_ar": {"type": "string"},
                            "description_ar": {"type": "string"},
                            "disciplines": {"type": "array", "items": {"type": "string"}},
                            "stakeholders": {"type": "array", "items": {"type": "string"}},
                            "evidence": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "ref": {"type": "string"},
                                        "quote": {"type": "string"},
                                    },
                                    "required": ["ref", "quote"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": [
                            "category", "certainty", "severity", "confidence", "title",
                            "description", "reasoning", "recommended_action",
                            "potential_impact", "title_ar", "description_ar",
                            "disciplines", "stakeholders", "evidence",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["findings"],
            "additionalProperties": False,
        },
    },
}


# --------------------------------------------------------------------------
# Evidence registry: what the model may cite, and the text a quote must match.
# --------------------------------------------------------------------------

@dataclass
class SourceRecord:
    ref: str
    source_type: str
    source_id: str
    label: str
    text: str
    detail: dict = field(default_factory=dict)


@dataclass
class EvidenceRegistry:
    records: dict[str, SourceRecord] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=dict)
    by_source: dict[tuple[str, str], str] = field(default_factory=dict)

    def add(self, prefix: str, source_type: str, source_id: str, label: str,
            text: str, **detail) -> SourceRecord:
        self.counters[prefix] = self.counters.get(prefix, 0) + 1
        ref = f"{prefix}{self.counters[prefix]}"
        record = SourceRecord(ref, source_type, str(source_id), label, text, detail)
        self.records[ref] = record
        self.by_source.setdefault((source_type, str(source_id)), ref)
        return record

    def ref_for(self, source_type: str, source_id) -> str | None:
        return self.by_source.get((source_type, str(source_id))) if source_id else None


def _clip(value, limit: int = TEXT_LIMIT) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").replace("“", '"').replace("”", '"')).strip().lower()


_WORD = re.compile(r"[\w؀-ۿ]+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def quote_supported(quote: str, text: str) -> bool:
    """Does the cited record actually say this?

    Verbatim containment first. Models normalise punctuation and casing, so a
    near-verbatim quote is also accepted — but only when every number in it
    appears in the record (a changed number is a changed fact) and nearly all
    of its words do.
    """
    q, t = _norm(quote).strip(' "\'.'), _norm(text)
    if len(q) < 2:
        return False
    if q in t:
        return True
    if any(number not in t for number in _NUMBER.findall(q)):
        return False
    words = [w for w in _WORD.findall(q) if len(w) > 2]
    if len(words) < 2:
        return False
    return sum(1 for w in words if w in t) / len(words) >= 0.8


# --------------------------------------------------------------------------
# Snapshot: read the project through the granted tools.
# --------------------------------------------------------------------------

def _task_line(task: dict, description: str | None = None) -> str:
    parts = [
        f'Task "{task.get("name")}"',
        f'code {task.get("taskCode")}' if task.get("taskCode") else None,
        f'status={task.get("status")}',
        f'progress={task.get("progressPercentage")}%' if task.get("progressPercentage") is not None else None,
        f'priority={task.get("priority")}' if task.get("priority") else None,
        f'planned {task.get("plannedStartDate") or "?"} to {task.get("plannedEndDate") or "?"}',
        f"description: {_clip(description)}" if description else None,
    ]
    return "; ".join(p for p in parts if p)


def _report_line(report: dict, registry: EvidenceRegistry) -> str:
    task_ref = registry.ref_for("TASK", report.get("taskId"))
    fields = [
        f'Site report dated {report.get("reportDate")}',
        f"for task [{task_ref}]" if task_ref else "not linked to a task",
        f'review={report.get("reviewStatus")}' if report.get("reviewStatus") else None,
        f'reported progress={report.get("progressPercentageReported")}%'
        if report.get("progressPercentageReported") is not None else None,
        f'summary: {_clip(report.get("summaryText"))}' if report.get("summaryText") else None,
        f'work completed: {_clip(report.get("workCompleted"))}' if report.get("workCompleted") else None,
        f'work in progress: {_clip(report.get("workInProgress"))}' if report.get("workInProgress") else None,
        f'delays: {_clip(report.get("delays"))}' if report.get("delays") else None,
        f'issues: {_clip(report.get("issuesSummary"))}' if report.get("issuesSummary") else None,
        f'weather: {_clip(report.get("weatherConditions"), 120)}' if report.get("weatherConditions") else None,
        f'workers={report.get("workersCount")}' if report.get("workersCount") is not None else None,
    ]
    return "; ".join(f for f in fields if f)


@dataclass
class Snapshot:
    registry: EvidenceRegistry
    project_text: str
    already_reported: list[str]
    coverage_notes: list[str]
    prior: list["PriorFinding"] = field(default_factory=list)
    #: Passages retrieved for a record, by that record's reference.
    related: dict[str, list[str]] = field(default_factory=dict)


SOURCE_ENGINE = "PROJECT_INTELLIGENCE_AGENT_V1"
_SOURCE_KEYS = {"tasks": "TASK", "siteReports": "SITE_REPORT", "designChanges": "DESIGN_CHANGE",
                "documents": "DOCUMENT"}


def _title_key(title: str) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall((title or "").lower()) if len(w) > 3)


@dataclass(frozen=True)
class PriorFinding:
    """An open finding this agent stored earlier, reduced to what identifies it."""

    identity: str | None
    title: frozenset[str]
    sources: frozenset[str]

    @classmethod
    def from_tool(cls, item: dict) -> "PriorFinding":
        affected = item.get("affected") or {}
        sources = {f"{kind}:{value}" for key, kind in _SOURCE_KEYS.items()
                   for value in affected.get(key) or []}
        return cls(affected.get("identity"), _title_key(item.get("title")), frozenset(sources))


def _jaccard(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def match_prior(finding: AgentFinding, prior: list[PriorFinding]) -> str | None:
    """The identity of an earlier finding about the same problem, if any.

    A language model names one problem differently on each run, and may file
    it under another category. The same problem is recognised by what it
    rests on (mostly the same records) or by what it is called (mostly the
    same words), never by category alone.
    """
    sources = frozenset(f"{e.source_type}:{e.source_id}" for e in finding.evidence)
    title = _title_key(finding.title)
    best, score = None, 0.0
    for item in prior:
        value = max(_jaccard(sources, item.sources), _jaccard(title, item.title))
        # One statement cited alone and the same statement cited with its
        # requirement are one problem described twice, not two problems.
        if sources and item.sources and (sources <= item.sources or item.sources <= sources):
            value = 1.0
        if value > score:
            best, score = item.identity, value
    return best if score >= 0.6 else None


def build_snapshot(context, today: date | None = None) -> Snapshot:
    today = today or date.today()
    registry = EvidenceRegistry()
    notes: list[str] = []

    project = context.data("get_project")
    status = context.data("get_project_status")

    tasks_payload = context.data("get_tasks", {"limit": TASK_LIMIT})
    tasks = tasks_payload.get("tasks", [])
    if isinstance(tasks_payload.get("total"), int) and tasks_payload["total"] > len(tasks):
        notes.append(f"Only {len(tasks)} of {tasks_payload['total']} tasks were analysed")

    def urgency(task):
        end = task.get("plannedEndDate") or "9999-12-31"
        return (0 if task.get("status") in {"blocked", "rework_required"} else 1, end)

    active = sorted((t for t in tasks if t.get("status") in ACTIVE_STATUSES), key=urgency)
    detailed: dict[str, str | None] = {}
    for task in active[:TASK_DETAIL_LIMIT]:
        result = context.call("get_task", {"taskId": task["id"]})
        if result.ok and isinstance(result.data, dict):
            detailed[task["id"]] = result.data.get("description")
    for task in tasks:
        registry.add("T", "TASK", task["id"], task.get("name") or "Task",
                     _task_line(task, detailed.get(task["id"])),
                     status=task.get("status"), progress=task.get("progressPercentage"))

    reports = context.data("get_site_reports", {"limit": 20}).get("reports", [])
    report_bodies = []
    for report in reports[:REPORT_DETAIL_LIMIT]:
        result = context.call("get_site_report", {"reportId": report["id"]})
        if result.ok and isinstance(result.data, dict) and result.data.get("report"):
            report_bodies.append(result.data["report"])
    if len(reports) > len(report_bodies):
        notes.append(f"{len(reports) - len(report_bodies)} older site report(s) were not read in full")
    for body in report_bodies:
        registry.add("R", "SITE_REPORT", body["id"], f'Site report {body.get("reportDate")}',
                     _report_line(body, registry), reportDate=body.get("reportDate"),
                     taskRef=registry.ref_for("TASK", body.get("taskId")))

    for issue in context.data("get_issues").get("issues", [])[:40]:
        registry.add("I", "ISSUE", issue["id"], issue.get("title") or "Issue",
                     f'Issue "{issue.get("title")}" status={issue.get("status")} '
                     f'severity={issue.get("severity")}')

    for change in context.data("get_design_changes", {"limit": 30}).get("designChanges", []):
        task_ref = registry.ref_for("TASK", change.get("taskId"))
        text = "; ".join(p for p in [
            f'Design change "{change.get("title")}" status={change.get("status")}',
            f'from {change.get("sourceDiscipline")} affecting {", ".join(change.get("affectedDisciplines") or []) or "unspecified"}',
            f"linked task [{task_ref}]" if task_ref else None,
            f'schedule impact {change.get("expectedScheduleImpactDays")} days'
            if change.get("expectedScheduleImpactDays") is not None else None,
            f'cost impact {change.get("expectedCostImpact")}'
            if change.get("expectedCostImpact") is not None else None,
            f'reason: {_clip(change.get("reason"), 250)}' if change.get("reason") else None,
            f'description: {_clip(change.get("description"))}' if change.get("description") else None,
            f'review notes: {_clip(change.get("reviewNotes"), 250)}' if change.get("reviewNotes") else None,
        ] if p)
        registry.add("DC", "DESIGN_CHANGE", change["id"], change.get("title") or "Design change", text)

    documents = context.data("list_documents", {"limit": 100}).get("documents", [])
    for document in documents[:50]:
        registry.add("D", "DOCUMENT", document["id"], document.get("title") or "Document",
                     f'Document "{document.get("title")}" type={document.get("documentType")} '
                     f'index={document.get("indexStatus")}')

    # Specification passages, retrieved per record: every site report (field
    # facts are where violations show up) and the live tasks. Each record is
    # later rendered with its own passages beside it, because a requirement
    # listed far away from the report that breaks it is easily overlooked.
    queries: list[tuple[str, str]] = []
    for body in report_bodies:
        text = " ".join(str(body.get(key) or "") for key in
                        ("summaryText", "workInProgress", "workCompleted", "issuesSummary", "delays"))
        ref = registry.ref_for("SITE_REPORT", body["id"])
        if text.strip() and ref:
            queries.append((ref, _clip(text, 300)))
    for task in active[:6]:
        description = detailed.get(task["id"]) or ""
        ref = registry.ref_for("TASK", task["id"])
        if ref:
            queries.append((ref, _clip(f'{task.get("name")}. {description}', 300)))
    chunk_refs: dict[str, str] = {}
    related: dict[str, list[str]] = {}
    retrieval_failed = False
    for owner, query in queries[:PASSAGE_QUERY_LIMIT]:
        if len(query) < 3:
            continue
        result = context.call("retrieve_passages", {"query": query, "limit": PASSAGES_PER_QUERY})
        if not result.ok:
            retrieval_failed = True
            continue
        for passage in (result.data or {}).get("passages", []):
            ref = chunk_refs.get(passage["chunkId"])
            if ref is None:
                ref = registry.add(
                    "P", passage["sourceType"], passage["sourceId"],
                    f'{passage.get("title")} p.{passage.get("page")}',
                    f'From "{passage.get("title")}" page {passage.get("page")}: '
                    f'"{_clip(passage.get("text"), 1200)}"',
                    page=passage.get("page"), chunkId=passage["chunkId"],
                ).ref
                chunk_refs[passage["chunkId"]] = ref
            related.setdefault(owner, []).append(ref)
    if retrieval_failed:
        notes.append("Document passage retrieval was unavailable for some queries")

    settled = {"RESOLVED", "DISMISSED", "FALSE_POSITIVE", "ACTIONED", "OUTDATED"}
    # This agent's own earlier findings come first and are matched afterwards,
    # so a re-run updates a finding instead of restating it under a new title.
    own = [item for item in context.data(
        "get_findings", {"limit": 100, "sourceEngine": SOURCE_ENGINE}).get("findings", [])
        if item.get("status") not in settled]
    prior = [PriorFinding.from_tool(item) for item in own]
    prior = [item for item in prior if item.identity]
    others = [item for item in context.data("get_findings", {"limit": 50}).get("findings", [])
              if item.get("status") not in settled and item.get("sourceEngine") != SOURCE_ENGINE]
    already = (
        [f'- [AI] {item.get("type")} ({item.get("severity")}): {item.get("title")}' for item in own]
        + [f'- {item.get("type")} ({item.get("severity")}): {item.get("title")}' for item in others]
    )[:60]

    snapshot_counts = (status or {}).get("snapshot") or {}
    project_text = (
        f'Project "{project.get("name")}" type={project.get("projectType")} '
        f'location={project.get("location")} status={project.get("status")} '
        f'planned {project.get("startDate")} to {project.get("plannedEndDate")}. '
        f"Today is {today.isoformat()}. Status snapshot: {json.dumps(snapshot_counts, default=str)[:600]}"
    )
    return Snapshot(registry, project_text, already, notes, prior, related)


def render_prompt(snapshot: Snapshot) -> str:
    sections: dict[str, list[str]] = {}
    titles = {"T": "Tasks", "R": "Site reports", "I": "Issues", "DC": "Design changes",
              "D": "Documents", "P": "Specification and document passages"}
    for ref, record in snapshot.registry.records.items():
        prefix = re.match(r"[A-Z]+", ref).group(0)
        sections.setdefault(prefix, []).append(f"[{ref}] {record.text}")
    body = [snapshot.project_text, ""]
    for prefix in ("T", "R", "I", "DC", "D", "P"):
        if sections.get(prefix):
            body.append(f"## {titles[prefix]}")
            body.extend(sections[prefix])
            body.append("")
    body.append("## Already reported (do not repeat)")
    body.extend(snapshot.already_reported or ["- nothing"])
    return "\n".join(body)


# --------------------------------------------------------------------------
# The model call, and the verification of what it returns.
# --------------------------------------------------------------------------

class ReasoningUnavailable(RuntimeError):
    pass


#: Injectable for tests; production builds an OpenAI client on first use.
client_factory = None


def _client():
    if client_factory is not None:
        return client_factory()
    if not settings.OPENAI_API_KEY:
        raise ReasoningUnavailable("OPENAI_API_KEY is not configured on this server")
    from app.ai.construction_analysis_service import OpenAI
    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=max(settings.OPENAI_TIMEOUT_SECONDS, 90),
                  max_retries=1)


def call_model(prompt: str, focus: str | None = None) -> list[dict]:
    system = SYSTEM_PROMPT.replace("{max_findings}", str(settings.AI_REASONING_MAX_FINDINGS))
    if focus:
        system += "\n\n" + focus
    try:
        response = _client().chat.completions.create(
            model=settings.AI_REASONING_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            response_format=RESPONSE_FORMAT,
        )
        content = response.choices[0].message.content or "{}"
        payload = json.loads(content)
    except ReasoningUnavailable:
        raise
    except Exception as error:
        raise ReasoningUnavailable(f"The reasoning model could not be used: {error}") from error
    findings = payload.get("findings") if isinstance(payload, dict) else None
    if not isinstance(findings, list):
        raise ReasoningUnavailable("The reasoning model returned an unexpected shape")
    return findings


def verify(raw: dict, registry: EvidenceRegistry) -> AgentFinding | None:
    """Turn one model finding into an `AgentFinding`, or reject it."""
    category = raw.get("category")
    if category not in CATEGORIES:
        return None
    cited = raw.get("evidence") or []
    evidence: list[Evidence] = []
    rejected = 0
    used: set[tuple[str, str]] = set()
    for item in cited:
        ref = str(item.get("ref") or "").strip().strip("[]").upper()
        record = registry.records.get(ref)
        quote = str(item.get("quote") or "")
        if record is None or not quote_supported(quote, record.text):
            rejected += 1
            continue
        key = (record.source_type, record.source_id)
        if key in used:
            continue
        used.add(key)
        evidence.append(Evidence(
            record.source_type, record.source_id, record.label,
            {"ref": ref, "quote": _clip(quote, 400), **record.detail},
        ))
    if not evidence:
        return None

    certainty = Certainty.DETECTED if raw.get("certainty") == "DETECTED" else Certainty.INFERRED
    if certainty is Certainty.DETECTED and len(evidence) < 2:
        certainty = Certainty.INFERRED  # one source cannot contradict itself
    try:
        confidence = float(raw.get("confidence") or 0.5)
    except (TypeError, ValueError):
        confidence = 0.5
    if rejected:
        confidence *= len(evidence) / (len(evidence) + rejected)
    confidence = round(max(0.05, min(confidence, MAX_CONFIDENCE[certainty])), 2)
    severity = raw.get("severity") if raw.get("severity") in SEVERITIES else "MEDIUM"

    tasks = [e.source_id for e in evidence if e.source_type == "TASK"]
    issues = [e.source_id for e in evidence if e.source_type == "ISSUE"]
    affected = {
        "analysisMethod": "LLM_REASONING",
        "promptVersion": PROMPT_VERSION,
        "category": category,
        "tasks": tasks,
        "siteReports": [e.source_id for e in evidence if e.source_type == "SITE_REPORT"],
        "designChanges": [e.source_id for e in evidence if e.source_type == "DESIGN_CHANGE"],
        "documents": [e.source_id for e in evidence if e.source_type == "DOCUMENT"],
        "disciplines": sorted({str(d).strip().lower() for d in raw.get("disciplines") or [] if str(d).strip()})[:6],
        "stakeholders": [str(s)[:60] for s in (raw.get("stakeholders") or [])][:6],
        "ar": {"title": _clip(raw.get("title_ar"), 200), "description": _clip(raw.get("description_ar"), 1200)},
        "rejectedEvidence": rejected,
    }
    identity = "|".join(sorted(f"{e.source_type}:{e.source_id}" for e in evidence))
    affected["identity"] = f"AI_{category}:{identity}"
    return AgentFinding(
        code=f"AI_{category}",
        certainty=certainty,
        severity=severity,
        confidence=confidence,
        title=_clip(raw.get("title"), 200) or category.replace("_", " ").title(),
        description=_clip(raw.get("description"), 1500),
        reason=_clip(raw.get("reasoning"), 1500),
        recommended_action=_clip(raw.get("recommended_action"), 800),
        potential_impact=_clip(raw.get("potential_impact"), 600) or None,
        evidence=evidence,
        affected=affected,
        related_task_ids=tasks,
        related_issue_ids=issues,
        identity_key=f"AI_{category}:{identity}",
    )


def _unavailable(reason: str) -> AgentFinding:
    return AgentFinding(
        code="AI_REASONING_UNAVAILABLE", certainty=Certainty.UNCERTAIN, severity="LOW",
        confidence=0.1, title="AI project review could not run",
        description="The project was not reviewed by the reasoning model, so absence of "
                    "AI findings does not mean the project is free of problems.",
        reason=reason,
        recommended_action="Check the AI provider configuration, then run the agent again.",
        affected={"analysisMethod": "LLM_REASONING", "promptVersion": PROMPT_VERSION},
        identity_key="AI_REASONING_UNAVAILABLE",
    )


FOCUSED_INSTRUCTION = (
    "FOCUSED CHECK. You are given ONE site report, the task it belongs to, and the "
    "specification passages most similar to it. Check every value, material, "
    "dimension, test, quantity, safety observation and status in the report against "
    "each passage and against the task record. Report every contradiction you can "
    "quote; ignore everything outside these records. A contradiction is something the "
    "report positively states that conflicts with a requirement or the task record. "
    "That the report does not mention a test, document or step is NOT a contradiction. "
    "Never report that records are consistent. If nothing conflicts, return an empty list."
)
PROJECT_INSTRUCTION = (
    "PROJECT REVIEW. Each site report has already been checked on its own against its "
    "task and specification; those results are listed under Already reported. Look "
    "for problems that need several records together: design changes not reflected "
    "in the tasks they affect, equipment or supply problems that threaten tasks "
    "planned in the coming weeks, sequencing and dependency risks, missing "
    "decision-critical information."
)


def focused_prompts(snapshot: Snapshot) -> list[str]:
    """One small prompt per site report: the report, its task, its passages."""
    prompts = []
    records = snapshot.registry.records
    for ref, record in records.items():
        if record.source_type != "SITE_REPORT":
            continue
        lines = [snapshot.project_text, "", f"[{ref}] {record.text}"]
        task_ref = record.detail.get("taskRef")
        if task_ref and task_ref in records:
            lines.append(f"[{task_ref}] {records[task_ref].text}")
        for passage in snapshot.related.get(ref, []):
            lines.append(f"[{passage}] {records[passage].text}")
        if len(lines) > 3:  # something to compare the report with
            prompts.append("\n".join(lines))
    return prompts


def _review(snapshot: Snapshot) -> list[dict]:
    """Stage A in parallel (one focused call per report), then stage B."""
    from concurrent.futures import ThreadPoolExecutor

    prompts = focused_prompts(snapshot) if settings.AI_REASONING_FOCUSED_CHECKS else []
    focused: list[dict] = []
    if prompts:
        def check(prompt):
            # One report's check failing loses that report's findings, not the
            # whole review; the project review below still has to succeed.
            try:
                return call_model(prompt, FOCUSED_INSTRUCTION)
            except ReasoningUnavailable as error:
                logger.warning("[Agents] focused report check failed: %s", error)
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(check, prompts))
        failed = sum(result is None for result in results)
        if failed:
            snapshot.coverage_notes.append(f"{failed} of {len(prompts)} focused report checks failed")
        for result in results:
            focused.extend(result or [])
    stage_b = Snapshot(
        snapshot.registry, snapshot.project_text,
        [f'- [AI] {item.get("category")}: {item.get("title")}' for item in focused
         if isinstance(item, dict)] + snapshot.already_reported,
        snapshot.coverage_notes, snapshot.prior, snapshot.related,
    )
    # Cross-record findings first: the per-report checks are many and would
    # otherwise fill the finding cap before the project review is heard.
    return call_model(render_prompt(stage_b), PROJECT_INSTRUCTION if prompts else None) + focused


def project_intelligence_agent(context) -> list[AgentFinding]:
    snapshot = build_snapshot(context)
    if not snapshot.registry.records:
        return [_unavailable("The principal can see no project records to analyse.")]
    try:
        raw_findings = _review(snapshot)
    except ReasoningUnavailable as error:
        logger.warning("[Agents] project intelligence unavailable: %s", error)
        return [_unavailable(str(error))]
    findings: list[AgentFinding] = []
    seen: set[str] = set()
    for raw in raw_findings[: settings.AI_REASONING_MAX_FINDINGS * 3]:
        if not isinstance(raw, dict):
            continue
        finding = verify(raw, snapshot.registry)
        if finding is None:
            continue
        # The two stages may describe one problem twice; keep the first.
        current = [PriorFinding(f.identity_key, _title_key(f.title),
                                frozenset(f"{e.source_type}:{e.source_id}" for e in f.evidence))
                   for f in findings]
        if match_prior(finding, current):
            continue
        earlier = match_prior(finding, snapshot.prior)
        if earlier:
            # Keep the stored finding's identity so the runtime refreshes that
            # row (and its single notification) rather than adding a twin.
            finding = replace(finding, identity_key=earlier,
                              affected={**finding.affected, "identity": earlier})
        if finding.identity_key in seen:
            continue
        seen.add(finding.identity_key)
        findings.append(finding)
        if len(findings) >= settings.AI_REASONING_MAX_FINDINGS:
            break
    logger.info("[Agents] project intelligence: %s raw, %s verified finding(s)",
                len(raw_findings), len(findings))
    return findings
