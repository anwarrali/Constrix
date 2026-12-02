"""Optional live evaluation against synthetic construction statements only.

Run from /app: python scripts/evaluate_adaptive_reports.py
This makes provider calls and prints no credentials or project records.
"""

from __future__ import annotations

from io import BytesIO
from time import perf_counter
import sys

from docx import Document

from app.services.adaptive_report_planner import plan_report
from app.services.site_report_docx import render_report_docx


SCENARIOS = [
    ("short_progress", "Today we finished electrical installation on the first floor. The second floor is still in progress.", "en"),
    ("technical_conflict", "During inspection of second-floor beams, the proposed HVAC duct route conflicted with beam B7. The contractor suggested moving the duct, but the MEP engineer has not approved the alternative. Ceiling installation may be delayed.", "en"),
    ("multiple_floors", "Ground floor painting is complete. First floor electrical work is 80% complete. Third floor plumbing is delayed because the pipes have not arrived.", "en"),
    ("long_visit", "At the morning site visit, we inspected the west stair core. The formwork had been removed. The consultant asked the contractor for cube test results before the next pour. Later, at the north wing, the electrical team showed revised conduit routing. No decision was made about the route near column C3. The contractor said it would submit a revised drawing tomorrow; this has not yet happened.", "en"),
    ("mixed_quantities", "The crew installed 12 m of 100 mm conduit on level 2. Four brackets remain to be fixed. Ask the supervisor to verify support spacing and record the inspection result.", "en"),
    ("arabic_progress", "اليوم خلصنا تمديدات الكهرباء بالطابق الأول، والطابق الثاني لسه الشغل فيه مستمر.", "ar"),
    ("arabic_to_english", "في تعارض بين دكت التكييف والجسر B7 بالطابق الثاني، ولسه مهندس MEP ما وافق على التعديل.", "en"),
    ("english_to_arabic", "The contractor proposed moving the duct around beam B7, but approval is pending.", "ar"),
    ("mixed_arabic_english", "بالطابق الثالث plumbing متأخر لأن fittings ما وصلت، والكهرباء بالأول 80 percent.", "ar"),
    ("correction", "The beam conflict is on the third floor. Correction: I first said second floor, but third floor is correct.", "en"),
    ("uncertain_delivery", "The contractor said the pipes might arrive tomorrow. Delivery has not been confirmed.", "en"),
    ("no_optional_fields", "The door frame at room R12 is misaligned by 8 mm and needs remeasurement.", "en"),
    ("independent_project", "On the independent clinic project, excavation at grid A2 was inspected and no reportable issue was observed.", "en"),
    ("company_project", "At the company tower project, the concrete pour at grid C4 covered 12 cubic metres according to the contractor's log. The site engineer has not verified the quantity.", "en"),
    ("arabic_risk", "لاحظنا crack عند العمود C3، ما في تشخيص مؤكد للسبب، وطلبنا فحص إضافي قبل اتخاذ قرار.", "ar"),
]


def main() -> None:
    selected = set(sys.argv[1:])
    for name, transcript, language in SCENARIOS:
        if selected and name not in selected:
            continue
        started = perf_counter()
        try:
            plan = plan_report(transcript, language)
            planning_seconds = perf_counter() - started
            docx = render_report_docx(None, {
                "project_name": "Synthetic evaluation project",
                "report_date": "2026-11-16", "engineer_name": "Test engineer",
            }, language=language, report_document=plan)
            Document(BytesIO(docx))
            types = ",".join(block.type for section in plan.sections for block in section.blocks)
            print(f"{name}\tPASS\t{planning_seconds:.2f}s\t{language}\t{types}\t{plan.title}", flush=True)
        except Exception as exc:
            print(f"{name}\tFAIL\t{perf_counter() - started:.2f}s\t{type(exc).__name__}: {exc}", flush=True)


if __name__ == "__main__":
    main()
