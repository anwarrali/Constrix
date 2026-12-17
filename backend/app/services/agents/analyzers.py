from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, timezone

from app.services.agents.contracts import AgentFinding, Certainty, Evidence

SITE_REPORT_SUBSTANCE_FIELDS = ("workCompleted", "workInProgress", "delays", "issuesSummary")
SUMMARY_SUBSTANCE_CHARS = 20


def report_has_substance(report: dict) -> bool:
    if any((report.get(field) or "").strip() for field in SITE_REPORT_SUBSTANCE_FIELDS):
        return True
    return len("".join((report.get("summaryText") or "").split())) >= SUMMARY_SUBSTANCE_CHARS

DELAY_TERMS = (
    "delay", "delayed", "late", "behind schedule", "stopped", "halted", "waiting",
    "تأخير", "متأخر", "توقف", "معطل", "بانتظار",
)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _mentions(text: str | None, terms) -> str | None:
    if not text:
        return None
    lowered = text.casefold()
    return next((term for term in terms if term in lowered), None)


def reported_delay(text: str | None) -> str | None:
    for sentence in re.split(r"[.;\n،]", (text or "").casefold()):
        if re.search(r"\b(no|not|without|never)\b|لا يوجد|لا تأخير|لا يوجد تأخير|بدون|لم يتأخر", sentence):
            continue
        if re.search(r"\b(if|may|might|could|potential|risk|expected|possible)\b|قد|احتمال|متوقع", sentence):
            continue
        for term in DELAY_TERMS:
            pattern = r"\b" + re.escape(term) + r"\b" if term.isascii() else re.escape(term)
            if re.search(pattern, sentence):
                return term
    return None


def potential_delay(text: str | None) -> bool:
    value = (text or "").casefold()
    if re.search(r"\b(no|not|without|never)\b|لا يوجد|لا تأخير|بدون", value):
        return False
    return bool(_mentions(value, DELAY_TERMS) and re.search(
        r"\b(if|may|might|could|potential|risk|expected|possible)\b|قد|احتمال|متوقع", value))


def _uncertain(code: str, title: str, reason: str, action: str, params: dict | None = None) -> AgentFinding:
    return AgentFinding(
        code=code, certainty=Certainty.UNCERTAIN, severity="INFO", confidence=0.3,
        title=title, description=reason, reason=reason, recommended_action=action,
        message_params=params or {},
    )


def site_report_agent(context) -> list[AgentFinding]:
    reports = context.data("get_site_reports", {"limit": 30}).get("reports", [])
    if not reports:
        return [_uncertain(
            "SITE_REPORTS_UNAVAILABLE", "No site reports could be read",
            "This project has no site reports available to this caller, so site "
            "conditions cannot be assessed.",
            "File a site report, or check whether your role can read them.",
        )]

    findings: list[AgentFinding] = []
    detail = [context.data("get_site_report", {"reportId": report["id"]}) for report in reports[:15]]
    bodies = [item.get("report") for item in detail if item.get("report")]

    empty = [report for report in bodies if not report_has_substance(report)]
    if empty:
        findings.append(AgentFinding(
            code="SITE_REPORTS_MISSING_CONTENT", certainty=Certainty.DETECTED,
            message_params={"count": len(empty), "total": len(bodies)},
            severity="MEDIUM", confidence=0.9,
            title=f"{len(empty)} site report(s) record no work detail",
            description=(
                f"{len(empty)} of the {len(bodies)} most recent reports contain no "
                "summary, completed work, work in progress, delays or issues."
            ),
            reason=(
                "A report with none of those four fields filled cannot support progress "
                "verification, and leaves the day unaccounted for."
            ),
            recommended_action="Ask the authors to complete the missing sections.",
            evidence=[
                Evidence("SITE_REPORT", report["id"], f"Report {report.get('reportDate') or report['id'][:8]}",
                         {"emptyFields": list(SITE_REPORT_SUBSTANCE_FIELDS)})
                for report in empty[:10]
            ],
            affected={"siteReports": [report["id"] for report in empty]},
        ))

    delayed = [
        (report, reported_delay(report.get("delays")) or reported_delay(report.get("issuesSummary")))
        for report in bodies
    ]
    delayed = [(report, term) for report, term in delayed if term]
    if delayed:
        findings.append(AgentFinding(
            code="SITE_REPORTED_DELAYS", certainty=Certainty.DETECTED,
            message_params={"count": len(delayed)},
            severity="HIGH" if len(delayed) >= 3 else "MEDIUM",
            confidence=0.9,
            title=f"{len(delayed)} site report(s) record a delay",
            description="These reports mention a delay; the schedule impact is not independently verified.",
            reason="Narrative claims were detected, not a computed delay to project completion.",
            recommended_action="Review the reported delays against the schedule.",
            evidence=[
                Evidence("SITE_REPORT", report["id"],
                         f"Report {report.get('reportDate') or report['id'][:8]}",
                         {"matchedTerm": term, "delays": (report.get("delays") or "")[:300]})
                for report, term in delayed[:10]
            ],
            affected={"siteReports": [report["id"] for report, _ in delayed]},
        ))

    possible = [report for report in bodies if potential_delay(report.get("delays"))
                or potential_delay(report.get("issuesSummary"))]
    if possible:
        findings.append(AgentFinding(
            code="SITE_POTENTIAL_DELAYS", identity_key="project",
            message_params={},
            certainty=Certainty.INFERRED, severity="MEDIUM", confidence=0.6,
            title="Reports describe possible delay, not established schedule impact",
            description="Conditional or future narrative impact requires verification.",
            reason="Potential narrative impact is separate from confirmed task dates or computed consequences.",
            recommended_action="Ask the engineer to establish whether work is actually delayed.",
            evidence=[Evidence("SITE_REPORT", report["id"], "Potential delay report",
                               {"impactKind": "HYPOTHETICAL", "delays": report.get("delays"),
                                "issuesSummary": report.get("issuesSummary")}) for report in possible],
            affected={"siteReports": [r["id"] for r in possible]},
        ))

    recurring = _recurring_phrases([report.get("issuesSummary") for report in bodies])
    if recurring:
        phrase, count = recurring
        findings.append(AgentFinding(
            code="SITE_RECURRING_ISSUE", identity_key=phrase, certainty=Certainty.INFERRED,
            message_params={"count": count, "phrase": phrase},
            severity="HIGH", confidence=0.65,
            title=f"The same issue wording appears in {count} reports",
            description=f"{count} separate reports mention {phrase!r}.",
            reason=(
                "Repetition across separate reports suggests an unresolved condition "
                "rather than isolated incidents. This is inferred from wording, so the "
                "reports may be describing different underlying causes."
            ),
            recommended_action="Check whether this represents one unresolved problem.",
            evidence=[
                Evidence("SITE_REPORT", report["id"], "Report mentioning the recurring phrase",
                         {"phrase": phrase})
                for report in bodies
                if phrase in (report.get("issuesSummary") or "").casefold()
            ][:10],
        ))

    tasks = {task["id"]: task for task in context.data("get_tasks", {"limit": 200}).get("tasks", [])}
    for report in bodies:
        reported = report.get("progressPercentageReported")
        task = tasks.get(report.get("taskId"))
        if reported is None or not task or task.get("progressPercentage") is None:
            continue
        gap = float(reported) - float(task["progressPercentage"])
        if gap >= 25:
            findings.append(AgentFinding(
                code="SITE_PROGRESS_CONFLICT", identity_key=f"task:{task['id']}", certainty=Certainty.DETECTED,
                message_params={"task": task["name"], "reported": reported, "recorded": task["progressPercentage"]},
                severity="MEDIUM", confidence=0.85,
                title=f"Reported progress exceeds the recorded task progress on {task['name']!r}",
                description=(
                    f"A site report states {reported}% while the task records "
                    f"{task['progressPercentage']}%."
                ),
                reason="Two records of the same work disagree by more than 25 percentage points.",
                recommended_action="Reconcile the report against the task before relying on either.",
                evidence=[
                    Evidence("SITE_REPORT", report["id"], "Reported progress", {"reported": reported}),
                    Evidence("TASK", task["id"], task["name"], {"recorded": task["progressPercentage"]}),
                ],
                affected={"tasks": [task["id"]], "siteReports": [report["id"]]},
                related_task_ids=[task["id"]],
            ))
    return findings


def _recurring_phrases(texts) -> tuple[str, int] | None:
    counts: Counter = Counter()
    for text in texts:
        if not text:
            continue
        for phrase in {p.strip().casefold() for p in re.split(r"[.\n;،]", text) if len(p.strip()) > 12}:
            counts[phrase] += 1
    for phrase, count in counts.most_common(1):
        if count >= 3:
            return phrase, count
    return None


def document_consistency_agent(context) -> list[AgentFinding]:
    listing = context.data("list_documents", {"limit": 100})
    documents = listing.get("documents", [])
    if not documents:
        return [_uncertain(
            listing.get("sourceState", "DOCUMENTS_UNAVAILABLE"), "No readable documents",
            "No documents in this project are readable by this caller, so consistency "
            "cannot be assessed.",
            "Upload project documents, or check your document access.",
        )]

    findings: list[AgentFinding] = []

    misfiled = [
        document for document in documents
        if document.get("suggestedDocumentType")
        and document.get("documentType")
        and document["suggestedDocumentType"] not in {"OTHER", document["documentType"].upper()}
    ]
    if misfiled:
        findings.append(AgentFinding(
            code="DOCUMENT_TYPE_DISAGREEMENT", certainty=Certainty.DETECTED,
            message_params={"count": len(misfiled)},
            severity="LOW", confidence=0.75,
            title=f"{len(misfiled)} document(s) are filed as something the file does not look like",
            description=(
                "The content-based classifier reached a different document kind than the "
                "uploader selected."
            ),
            reason=(
                "A misfiled document is invisible to anything that searches by type. The "
                "uploader may still be right — this is a disagreement, not a correction."
            ),
            recommended_action="Confirm the document type on each of these.",
            evidence=[
                Evidence("DOCUMENT", document["id"], document["title"], {
                    "filedAs": document["documentType"],
                    "detectedAs": document["suggestedDocumentType"],
                    "format": document.get("detectedFormat"),
                })
                for document in misfiled[:10]
            ],
            affected={"documents": [document["id"] for document in misfiled]},
        ))

    by_kind: dict[str, list] = {}
    for document in documents:
        by_kind.setdefault((document.get("documentType") or "other").upper(), []).append(document)
    for kind in ("SPECIFICATION", "CONTRACT", "BOQ"):
        group = by_kind.get(kind, [])
        unindexed = [item for item in group if item.get("indexStatus") != "READY"]
        if len(group) >= 2 and len(unindexed) == len(group):
            findings.append(AgentFinding(
                code=f"{kind}_NOT_INDEXED", certainty=Certainty.DETECTED,
                message_params={"count": len(group)},
                severity="MEDIUM", confidence=0.9,
                title=f"None of the {len(group)} {kind.lower()} documents are indexed",
                description=(
                    f"{len(group)} documents of this kind exist and none has been indexed, "
                    "so their contents cannot be compared or cited."
                ),
                reason=(
                    "Consistency between documents of the same governing kind can only be "
                    "checked against their text, which requires indexing."
                ),
                recommended_action=f"Index these {kind.lower()} documents to enable content checks.",
                evidence=[
                    Evidence("DOCUMENT", item["id"], item["title"], {"indexStatus": item.get("indexStatus")})
                    for item in unindexed[:10]
                ],
                affected={"documents": [item["id"] for item in unindexed]},
            ))

    comparable = [
        item for kind in ("SPECIFICATION", "BOQ", "CONTRACT")
        for item in by_kind.get(kind, []) if item.get("indexStatus") == "READY"
    ]
    if len(comparable) >= 2:
        answer = context.data("query_project_knowledge", {
            "question": "What material grades, tolerances or quantities are specified?",
        })
        if answer.get("found"):
            findings.append(AgentFinding(
                code="DOCUMENT_REQUIREMENTS_RETRIEVED", certainty=Certainty.RECOMMENDATION,
                message_params={},
                severity="INFO", confidence=0.7,
                title="Specification requirements were retrieved for review",
                description=(answer.get("answer") or "")[:1000],
                reason="Retrieved from indexed documents of governing kinds, with citations.",
                recommended_action=(
                    "Review the cited passages against each other; automated contradiction "
                    "detection between passages is not implemented."
                ),
                evidence=[
                    Evidence(citation.get("sourceType", "DOCUMENT"), str(citation.get("sourceId")),
                             citation.get("title") or "Cited passage",
                             {"page": citation.get("page"), "snippet": citation.get("snippet")})
                    for citation in (answer.get("citations") or [])[:10]
                ] or [Evidence("DOCUMENT", comparable[0]["id"], comparable[0]["title"], {})],
                affected={"documents": [item["id"] for item in comparable]},
            ))
    elif len(comparable) == 1:
        findings.append(_uncertain(
            "DOCUMENT_COMPARISON_NOT_POSSIBLE", "Only one indexed governing document",
            "Consistency needs at least two related documents to compare; only one "
            "specification, BOQ or contract is indexed.",
            "Index a second related document to enable comparison.",
        ))
    return findings


def revision_impact_agent(context) -> list[AgentFinding]:
    analysis = context.data("analyze_ifc")
    changes = context.data("get_design_changes", {"limit": 30}).get("designChanges", [])

    if not analysis and not changes:
        return [_uncertain(
            "NO_REVISIONS_AVAILABLE", "No revisions to assess",
            "This project has no processed IFC revision and no design changes readable "
            "by this caller.",
            "Upload a model revision or raise a design change.",
        )]

    findings: list[AgentFinding] = []

    if analysis:
        interference = analysis.get("interference") or {}
        counts = analysis.get("findingsBySeverity") or {}
        serious = counts.get("HIGH", 0) + counts.get("CRITICAL", 0)
        if serious:
            findings.append(AgentFinding(
                code="REVISION_CARRIES_SERIOUS_FINDINGS", certainty=Certainty.DETECTED,
                message_params={"serious": serious, "revision": analysis.get("revision"), "total": analysis.get("findingCount")},
                severity="HIGH", confidence=0.9,
                title=f"The current revision carries {serious} high-severity coordination finding(s)",
                description=(
                    f"Revision {analysis.get('revision')} has {analysis.get('findingCount')} "
                    f"coordination findings, {serious} of them high severity or above."
                ),
                reason="Counted from stored coordination findings on the active revision.",
                recommended_action="Review the findings before issuing this revision for construction.",
                evidence=[Evidence("IFC_VERSION", analysis["versionId"],
                                   f"Revision {analysis.get('revision')}",
                                   {"findingsBySeverity": counts, "interference": interference})],
                affected={"ifcVersions": [analysis["versionId"]]},
            ))
        elif interference.get("analysed") is False:
            findings.append(_uncertain(
                "REVISION_NOT_ANALYSED", "The revision was not fully analysed",
                f"Interference analysis did not run: {interference.get('skippedReason')}.",
                "Check that geometry processing succeeded for this revision.",
                {"skippedReason": interference.get("skippedReason")},
            ))

    tasks = context.data("get_tasks", {"limit": 200}).get("tasks", [])
    open_tasks = [task for task in tasks if task.get("status") not in {"done", "cancelled"}]
    for change in changes:
        impact_days = change.get("expectedScheduleImpactDays")
        if not impact_days:
            continue
        disciplines = change.get("affectedDisciplines") or []
        findings.append(AgentFinding(
            code="REVISION_DECLARES_SCHEDULE_IMPACT", certainty=Certainty.FACT,
            message_params={"change": change["title"], "days": impact_days, "disciplines": ", ".join(disciplines)},
            severity="HIGH" if impact_days >= 7 else "MEDIUM", confidence=1.0,
            title=f"Design change {change['title']!r} declares {impact_days} day(s) of schedule impact",
            description=(
                f"The change states a {impact_days}-day impact affecting "
                f"{', '.join(disciplines) or 'unspecified disciplines'}."
            ),
            reason="Read from the design change's own declared impact field.",
            recommended_action="Reflect the declared impact in the affected tasks' dates.",
            evidence=[Evidence("DESIGN_CHANGE", change["id"], change["title"], {
                "scheduleImpactDays": impact_days,
                "costImpact": change.get("expectedCostImpact"),
                "affectedDisciplines": disciplines,
                "status": change.get("status"),
            })],
            affected={"designChanges": [change["id"]]},
            potential_impact=f"Up to {impact_days} days on dependent work.",
        ))
        candidates = [
            task for task in open_tasks
            if change.get("taskId") == task["id"]
        ]
        if candidates:
            findings.append(AgentFinding(
                code="REVISION_LINKED_TASK_AT_RISK", identity_key=f"change:{change['id']}", certainty=Certainty.INFERRED,
                message_params={"change": change["title"], "count": len(candidates)},
                severity="MEDIUM", confidence=0.7,
                title=f"Open work is linked to design change {change['title']!r}",
                description=f"{len(candidates)} open task(s) are linked to this change.",
                reason=(
                    "The link is explicit in the record, but whether the change actually "
                    "disrupts the work is a judgement the platform cannot make."
                ),
                recommended_action="Confirm whether these tasks need rescheduling.",
                evidence=[Evidence("TASK", task["id"], task["name"], {"status": task.get("status")})
                          for task in candidates],
                affected={"tasks": [task["id"] for task in candidates]},
                related_task_ids=[task["id"] for task in candidates],
            ))
    return findings


RFI_CARRIER = "design change"

RFI_OVERDUE_DAYS = 7


def rfi_agent(context) -> list[AgentFinding]:
    changes = context.data("get_design_changes", {"limit": 50}).get("designChanges", [])
    if not changes:
        return [_uncertain(
            "NO_RFIS_AVAILABLE", "No requests to assess",
            f"This project has no {RFI_CARRIER} records readable by this caller. "
            "This platform records requests for information as design changes.",
            f"Raise a {RFI_CARRIER} when a clarification is needed.",
        )]

    findings: list[AgentFinding] = []
    awaiting = [change for change in changes if (change.get("status") or "").upper() == "PROPOSED"]

    overdue = []
    for change in awaiting:
        raised = change.get("createdAt")
        if not raised:
            continue
        try:
            age = (_today() - datetime.fromisoformat(str(raised).replace("Z", "+00:00")).date()).days
        except ValueError:
            continue
        if age >= RFI_OVERDUE_DAYS:
            overdue.append((change, age))

    if overdue:
        findings.append(AgentFinding(
            code="RFI_OVERDUE", certainty=Certainty.DETECTED,
            message_params={"count": len(overdue), "days": RFI_OVERDUE_DAYS},
            severity="HIGH" if len(overdue) >= 3 else "MEDIUM",
            confidence=0.9,
            title=f"{len(overdue)} request(s) have been awaiting a response for {RFI_OVERDUE_DAYS}+ days",
            description=(
                f"These {RFI_CARRIER} records are still PROPOSED and have not been "
                f"reviewed. This platform records requests for information as {RFI_CARRIER}s."
            ),
            reason=(
                f"Counted from status and age. A request left unanswered for "
                f"{RFI_OVERDUE_DAYS} days blocks whoever raised it."
            ),
            recommended_action="Assign a reviewer to each outstanding request.",
            evidence=[
                Evidence("DESIGN_CHANGE", change["id"], change["title"],
                         {"ageDays": age, "status": change.get("status"),
                          "sourceDiscipline": change.get("sourceDiscipline")})
                for change, age in overdue[:10]
            ],
            affected={"designChanges": [change["id"] for change, _ in overdue]},
        ))
    elif awaiting:
        findings.append(AgentFinding(
            code="RFI_AWAITING_RESPONSE", certainty=Certainty.FACT,
            message_params={"count": len(awaiting)},
            severity="INFO", confidence=1.0,
            title=f"{len(awaiting)} request(s) are awaiting a response",
            description=f"These {RFI_CARRIER} records are proposed and not yet reviewed.",
            reason="Read from status; none has passed the overdue threshold.",
            recommended_action="No action needed yet; they are within the response window.",
            evidence=[Evidence("DESIGN_CHANGE", change["id"], change["title"],
                               {"status": change.get("status")})
                      for change in awaiting[:10]],
            affected={"designChanges": [change["id"] for change in awaiting]},
        ))

    by_discipline = Counter(
        change.get("sourceDiscipline") for change in changes if change.get("sourceDiscipline")
    )
    for discipline, count in by_discipline.most_common(1):
        if count >= 3:
            related = [c for c in changes if c.get("sourceDiscipline") == discipline]
            findings.append(AgentFinding(
                code="RFI_RECURRING_AREA", identity_key=discipline, certainty=Certainty.INFERRED,
                message_params={"count": count, "discipline": discipline},
                severity="MEDIUM", confidence=0.65,
                title=f"{count} requests originate from {discipline}",
                description=f"{discipline} has raised {count} requests on this project.",
                reason=(
                    "A concentration of requests from one discipline often indicates unclear "
                    "documentation in that area. It can equally mean that discipline is simply "
                    "the most active, which is why this is an inference."
                ),
                recommended_action=f"Review whether {discipline} documentation needs clarification.",
                evidence=[Evidence("DESIGN_CHANGE", change["id"], change["title"],
                                   {"sourceDiscipline": discipline})
                          for change in related[:10]],
                affected={"designChanges": [change["id"] for change in related]},
            ))
    return findings


def schedule_risk_agent(context) -> list[AgentFinding]:
    tasks = context.data("get_tasks", {"limit": 200}).get("tasks", [])
    if not tasks:
        return [_uncertain(
            "NO_TASKS_AVAILABLE", "No tasks to assess",
            "No tasks in this project are readable by this caller, so schedule risk "
            "cannot be assessed.",
            "Check whether your role can see this project's tasks.",
        )]

    findings: list[AgentFinding] = []
    today = _today()
    open_tasks = [task for task in tasks if task.get("status") not in {"done", "cancelled"}]

    def parse(value):
        try:
            return date.fromisoformat(value) if value else None
        except (TypeError, ValueError):
            return None

    overdue = [
        task for task in open_tasks
        if (end := parse(task.get("plannedEndDate"))) and end < today
    ]
    if overdue:
        findings.append(AgentFinding(
            code="SCHEDULE_TASKS_OVERDUE", certainty=Certainty.FACT,
            message_params={"count": len(overdue)},
            severity="HIGH" if len(overdue) >= 3 else "MEDIUM", confidence=1.0,
            title=f"{len(overdue)} task(s) are past their planned end date",
            description="These tasks are not complete and their planned end date has passed.",
            reason="Read from planned end dates against today; nothing is inferred.",
            recommended_action="Reschedule or escalate each overdue task.",
            evidence=[
                Evidence("TASK", task["id"], task["name"], {
                    "plannedEndDate": task.get("plannedEndDate"),
                    "status": task.get("status"),
                    "progressPercentage": task.get("progressPercentage"),
                })
                for task in overdue[:15]
            ],
            affected={"tasks": [task["id"] for task in overdue]},
            related_task_ids=[task["id"] for task in overdue],
        ))

    stalled = [
        task for task in open_tasks
        if task.get("status") == "in_progress"
        and (task.get("progressPercentage") or 0) < 25
        and (start := parse(task.get("plannedStartDate")))
        and (today - start).days >= 14
    ]
    if stalled:
        findings.append(AgentFinding(
            code="SCHEDULE_TASKS_STALLED", certainty=Certainty.INFERRED,
            message_params={"count": len(stalled)},
            severity="MEDIUM", confidence=0.7,
            title=f"{len(stalled)} task(s) appear stalled",
            description=(
                "These tasks started at least two weeks ago and are still below 25% progress."
            ),
            reason=(
                "Low progress over an extended period usually indicates a blockage, but "
                "progress may simply not have been recorded — which is why this is inferred "
                "rather than stated."
            ),
            recommended_action="Confirm whether these are blocked or just unreported.",
            evidence=[
                Evidence("TASK", task["id"], task["name"], {
                    "plannedStartDate": task.get("plannedStartDate"),
                    "progressPercentage": task.get("progressPercentage"),
                })
                for task in stalled[:15]
            ],
            affected={"tasks": [task["id"] for task in stalled]},
            related_task_ids=[task["id"] for task in stalled],
        ))

    blocked = [task for task in open_tasks if task.get("status") == "blocked"]
    if blocked:
        findings.append(AgentFinding(
            code="SCHEDULE_TASKS_BLOCKED", certainty=Certainty.FACT,
            message_params={"count": len(blocked)},
            severity="HIGH", confidence=1.0,
            title=f"{len(blocked)} task(s) are marked blocked",
            description="These tasks carry the blocked status.",
            reason="Read from task status.",
            recommended_action="Resolve the blockers or reschedule the dependent work.",
            evidence=[Evidence("TASK", task["id"], task["name"], {"status": "blocked"})
                      for task in blocked[:15]],
            affected={"tasks": [task["id"] for task in blocked]},
            related_task_ids=[task["id"] for task in blocked],
        ))

    undated = [task for task in open_tasks if not task.get("plannedEndDate")]
    if undated and len(undated) == len(open_tasks):
        findings.append(_uncertain(
            "SCHEDULE_NO_DATES", "No open task carries a planned end date",
            f"All {len(undated)} open tasks are undated, so schedule risk cannot be assessed.",
            "Add planned dates so schedule risk can be evaluated.",
            {"count": len(undated)},
        ))
    elif undated:
        findings.append(AgentFinding(
            code="SCHEDULE_TASKS_UNDATED", certainty=Certainty.DETECTED,
            message_params={"count": len(undated)},
            severity="LOW", confidence=0.9,
            title=f"{len(undated)} open task(s) have no planned end date",
            description="These tasks cannot contribute to schedule analysis.",
            reason="Counted from tasks with no planned end date.",
            recommended_action="Add planned dates to these tasks.",
            evidence=[Evidence("TASK", task["id"], task["name"], {"plannedEndDate": None})
                      for task in undated[:15]],
            affected={"tasks": [task["id"] for task in undated]},
        ))

    site_findings = context.data("get_findings", {
        "sourceEngine": "SITE_REPORT_AGENT_V1", "limit": 50,
    }).get("findings", [])
    reported_delays = [
        item for item in site_findings
        if item.get("type") == "SITE_REPORTED_DELAYS" and item.get("status") in {"NEW", "OPEN"}
    ]
    if reported_delays and not overdue:
        findings.append(AgentFinding(
            code="SCHEDULE_SITE_DELAYS_NOT_REFLECTED", certainty=Certainty.INFERRED,
            message_params={},
            severity="MEDIUM", confidence=0.65,
            title="Site reports record delays that the schedule does not show",
            description=(
                "The Site Report Agent found delays recorded on site, but no task is "
                "past its planned end date."
            ),
            reason=(
                "Either the schedule has not been updated to reflect what site is "
                "reporting, or the delays are being absorbed within float. The records "
                "alone cannot distinguish the two, so this is an inference."
            ),
            recommended_action="Check whether the reported delays need reflecting in the dates.",
            evidence=[
                Evidence("AI_INSIGHT", item["id"], item["title"],
                         {"severity": item.get("severity"), "sourceEngine": item.get("sourceEngine")})
                for item in reported_delays[:5]
            ],
        ))

    reports = context.data("get_site_reports", {"limit": 15}).get("reports", [])
    if reports and not overdue and not blocked:
        findings.append(_uncertain(
            "SCHEDULE_SITE_CROSS_CHECK_INCONCLUSIVE",
            "Site reports exist but no schedule slippage is recorded",
            "Site reports have been filed and no task is overdue or blocked. Whether "
            "reported site conditions have affected the schedule cannot be determined "
            "from task records alone.",
            "Compare the latest site reports against the schedule manually.",
        ))
    return findings
