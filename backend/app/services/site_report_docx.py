"""Validate and deterministically render scoped DOCX report templates."""

from __future__ import annotations

import re
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.document import Document as DocumentType
from docx.enum.table import WD_TABLE_DIRECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor
from docx.oxml import OxmlElement
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph

from app.models.company import Company
from app.schemas.report_document import ReportDocument


DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_DOCX_BYTES = 10 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
PLACEHOLDER = re.compile(r"{{\s*([a-z][a-z0-9_]*)\s*}}")
ALLOWED_PLACEHOLDERS = frozenset({
    "company_name", "project_name", "project_location", "report_title",
    "report_number", "report_date", "engineer_name", "weather",
    "workers_count", "equipment", "completed_work", "ongoing_work",
    "materials_deliveries", "issues_and_delays", "safety_observations",
    "quality_observations", "observations", "follow_up_actions", "notes",
    "author_acknowledgement", "acknowledged_at",
    "report_body",
})

DEFAULT_REPORT_LABELS = {
    "en": (
        ("Report number", "report_number"),
        ("Project", "project_name"), ("Location", "project_location"),
        ("Date", "report_date"), ("Reporting engineer", "engineer_name"),
        ("Weather", "weather"), ("Workers", "workers_count"),
        ("Equipment", "equipment"), ("Completed work", "completed_work"),
        ("Ongoing work", "ongoing_work"),
        ("Materials / deliveries", "materials_deliveries"),
        ("Issues / delays", "issues_and_delays"),
        ("Safety", "safety_observations"), ("Quality", "quality_observations"),
        ("Follow-up", "follow_up_actions"), ("Notes", "notes"),
        ("Acknowledgement", "author_acknowledgement"),
    ),
    "ar": (
        ("رقم التقرير", "report_number"),
        ("المشروع", "project_name"), ("الموقع", "project_location"),
        ("التاريخ", "report_date"), ("المهندس المُعِدّ", "engineer_name"),
        ("حالة الطقس", "weather"), ("عدد العمال", "workers_count"),
        ("المعدات", "equipment"), ("الأعمال المنجزة", "completed_work"),
        ("الأعمال قيد التنفيذ", "ongoing_work"),
        ("المواد والتوريدات", "materials_deliveries"),
        ("المشكلات والتأخيرات", "issues_and_delays"),
        ("ملاحظات السلامة", "safety_observations"),
        ("ملاحظات الجودة", "quality_observations"),
        ("إجراءات المتابعة", "follow_up_actions"), ("ملاحظات", "notes"),
        ("الإقرار", "author_acknowledgement"),
    ),
}


class UnsafeDocxTemplate(ValueError):
    pass


def validate_docx_template(data: bytes) -> list[str]:
    if not data or len(data) > MAX_DOCX_BYTES:
        raise UnsafeDocxTemplate("The Word template must be between 1 byte and 10 MB")
    try:
        with ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise UnsafeDocxTemplate("The uploaded file is not a valid DOCX document")
            if any(name.startswith("/") or ".." in name.replace("\\", "/").split("/") for name in names):
                raise UnsafeDocxTemplate("The Word template contains an unsafe archive path")
            if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise UnsafeDocxTemplate("The expanded Word template is too large")
            lowered = {name.lower() for name in names}
            if any(
                "vbaproject" in name
                or name.startswith("word/embeddings/")
                or name.startswith("word/activex/")
                for name in lowered
            ):
                raise UnsafeDocxTemplate("Macros and embedded executable objects are not supported")
            xml_parts = [
                archive.read(name).decode("utf-8", errors="ignore")
                for name in names
                if name.startswith("word/") and name.endswith((".xml", ".rels"))
            ]
            if any('TargetMode="External"' in xml or "TargetMode='External'" in xml for xml in xml_parts):
                raise UnsafeDocxTemplate("External links are not supported in report templates")
            placeholders = {match.group(1) for xml in xml_parts for match in PLACEHOLDER.finditer(xml)}
    except (BadZipFile, KeyError, OSError) as exc:
        raise UnsafeDocxTemplate("The uploaded file is not a valid DOCX document") from exc
    try:
        document = Document(BytesIO(data))
        texts = list(_container_texts(document))
        for section in document.sections:
            texts.extend(_container_texts(section.header))
            texts.extend(_container_texts(section.footer))
        placeholders.update(match.group(1) for text in texts for match in PLACEHOLDER.finditer(text))
    except Exception as exc:
        raise UnsafeDocxTemplate("The Word template could not be opened safely") from exc
    placeholders = sorted(placeholders)
    unknown = sorted(set(placeholders) - ALLOWED_PLACEHOLDERS)
    if unknown:
        raise UnsafeDocxTemplate(f"Unsupported template variables: {', '.join(unknown)}")
    if not placeholders:
        raise UnsafeDocxTemplate("The Word template must contain at least one supported {{variable}}")
    return placeholders


def _container_texts(container: DocumentType | _Cell):
    for paragraph in container.paragraphs:
        yield paragraph.text
    for table in container.tables:
        for row in table.rows:
            for cell in row.cells:
                yield from _container_texts(cell)


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(item).strip() for item in value if str(item).strip())
    return str(value).strip()


def report_context(
    report,
    project,
    engineer,
    company: Company | None,
) -> dict[str, str]:
    data = dict(report.structured_data or {})
    issues = _text(data.get("issuesSummary") or report.issues_summary)
    delays = _text(data.get("delays") or report.delays)
    safety = _text(data.get("safetyObservations"))
    quality = _text(data.get("qualityObservations"))
    general = _text(data.get("summaryText") or report.summary_text)
    acknowledgement = ""
    language = (report.template_snapshot or {}).get("language", "en")
    if report.acknowledged_by_id and report.acknowledged_at:
        acknowledgement = (
            f"أقرّه {engineer.full_name}"
            if language == "ar"
            else f"Acknowledged by {engineer.full_name}"
        )
    context = {
        # An independent project has no company brand. Leaving this blank lets
        # the deterministic default renderer use its neutral Site Report title.
        "company_name": _text(company.name if company else None),
        "project_name": _text(project.name),
        "project_location": _text(data.get("location") or project.location),
        "report_title": _text((report.template_snapshot or {}).get("name") or "Site Report"),
        "report_number": f"SR-{str(report.id).split('-')[0].upper()}-V{report.report_version}",
        "report_date": report.report_date.isoformat(),
        "engineer_name": _text(engineer.full_name),
        "weather": _text(data.get("weatherConditions") or report.weather_conditions),
        "workers_count": _text(data.get("workersCount") if "workersCount" in data else report.workers_count),
        "equipment": _text(data.get("equipment") or report.equipment),
        "completed_work": _text(data.get("workCompleted") or report.work_completed),
        "ongoing_work": _text(data.get("workInProgress") or report.work_in_progress),
        "materials_deliveries": _text(data.get("materialsDeliveries")),
        "issues_and_delays": "\n".join(part for part in (issues, delays) if part),
        "safety_observations": safety,
        "quality_observations": quality,
        "observations": "\n".join(part for part in (general, safety, quality) if part),
        "follow_up_actions": _text(data.get("followUpActions")),
        "notes": _text(data.get("notes") or report.notes),
        "author_acknowledgement": acknowledgement,
        "acknowledged_at": report.acknowledged_at.isoformat() if report.acknowledged_at else "",
    }
    # Keep every schema field available to the deterministic default renderer.
    # These internal keys are not DOCX placeholders, so the public placeholder
    # allow-list remains closed and safe.
    context.update({f"field:{key}": _text(value) for key, value in data.items()})
    return context


def _replace_paragraph(paragraph: Paragraph, values: dict[str, str]) -> None:
    source = paragraph.text
    if not PLACEHOLDER.search(source):
        return
    rendered = PLACEHOLDER.sub(lambda match: values.get(match.group(1), ""), source)
    if paragraph.runs:
        paragraph.runs[0].text = rendered
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(rendered)


def _replace_table(table: Table, values: dict[str, str]) -> None:
    for row in table.rows:
        for cell in row.cells:
            _replace_container(cell, values)


def _replace_container(container: DocumentType | _Cell, values: dict[str, str]) -> None:
    for paragraph in container.paragraphs:
        _replace_paragraph(paragraph, values)
    for table in container.tables:
        _replace_table(table, values)


def _set_paragraph_rtl(paragraph: Paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    paragraph_properties = paragraph._p.get_or_add_pPr()
    if paragraph_properties.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}bidi") is None:
        paragraph_properties.append(OxmlElement("w:bidi"))


def render_report_docx(
    template_bytes: bytes | None,
    values: dict[str, str],
    *,
    language: str = "en",
    fields: list[dict] | None = None,
    report_document: dict | ReportDocument | None = None,
) -> bytes:
    language = "ar" if language == "ar" else "en"
    plan = ReportDocument.model_validate(report_document) if report_document is not None else None
    if plan and plan.language != language:
        raise ValueError("Report document language does not match the selected language")
    if template_bytes:
        validate_docx_template(template_bytes)
        document = Document(BytesIO(template_bytes))
    else:
        document = Document()
    if plan:
        # A branded shell inserts at {{report_body}}. Older structured company
        # templates have no marker: retain their fixed content and append the
        # adaptive narrative so no engineer-reported detail is silently lost.
        _render_adaptive_body(document, plan, values)
        _replace_container(document, values)
        for section in document.sections:
            _replace_container(section.header, values)
            _replace_container(section.footer, values)
        output = BytesIO()
        document.save(output)
        Document(BytesIO(output.getvalue()))
        return output.getvalue()
    if not template_bytes:
        fallback_title = "تقرير الموقع" if language == "ar" else "Site Report"
        headings = [
            document.add_heading(values.get("company_name") or fallback_title, level=1),
            document.add_heading(values.get("report_title") or fallback_title, level=2),
        ]
        table = document.add_table(rows=0, cols=2)
        table.style = "Table Grid"
        if language == "ar":
            table.table_direction = WD_TABLE_DIRECTION.RTL
            for heading in headings:
                _set_paragraph_rtl(heading)
        rows = DEFAULT_REPORT_LABELS[language]
        if fields:
            metadata = (
                (("رقم التقرير", "report_number"), ("المشروع", "project_name"),
                 ("المهندس المُعِدّ", "engineer_name"))
                if language == "ar"
                else (("Report number", "report_number"), ("Project", "project_name"),
                      ("Reporting engineer", "engineer_name"))
            )
            ordered_fields = sorted(fields, key=lambda item: int(item.get("order", 0)))
            rows = metadata + tuple(
                (
                    _text(field.get("labelAr" if language == "ar" else "labelEn"))
                    or _text(field.get("key")),
                    f"field:{field.get('key')}",
                )
                for field in ordered_fields
            )
        for label, key in rows:
            cells = table.add_row().cells
            cells[0].text = label
            cells[1].text = values.get(key, "")
            if language == "ar":
                for cell in cells:
                    for paragraph in cell.paragraphs:
                        _set_paragraph_rtl(paragraph)
    _replace_container(document, values)
    for section in document.sections:
        _replace_container(section.header, values)
        _replace_container(section.footer, values)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _style_paragraph(paragraph: Paragraph, *, language: str, heading: bool = False) -> None:
    if language == "ar":
        _set_paragraph_rtl(paragraph)
    else:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.space_after = Pt(8 if heading else 6)
    if heading:
        paragraph.paragraph_format.keep_with_next = True
    for run in paragraph.runs:
        run.font.name = "Arial" if language == "ar" else "Aptos"
        run.font.size = Pt(16 if heading else 12)
        run.font.bold = heading
        run.font.color.rgb = RGBColor(0, 0, 0)
        if language == "ar":
            rpr = run._r.get_or_add_rPr()
            if rpr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rtl") is None:
                rpr.append(OxmlElement("w:rtl"))


def _render_adaptive_body(document: DocumentType, plan: ReportDocument, values: dict[str, str]) -> None:
    marker = next((p for p in document.paragraphs if "{{report_body}}" in p.text), None)
    anchor = marker._p if marker is not None else None
    if marker is not None:
        marker.text = ""

    def place(element):
        nonlocal anchor
        if anchor is not None:
            anchor.addnext(element)
            anchor = element

    title = document.add_paragraph(plan.title)
    place(title._p)
    _style_paragraph(title, language=plan.language, heading=True)
    if plan.subtitle:
        subtitle = document.add_paragraph(plan.subtitle)
        place(subtitle._p)
        _style_paragraph(subtitle, language=plan.language)
    labels = (("المشروع", "project_name"), ("التاريخ", "report_date"), ("المهندس", "engineer_name")) if plan.language == "ar" else (("Project", "project_name"), ("Date", "report_date"), ("Engineer", "engineer_name"))
    for label, key in labels:
        paragraph = document.add_paragraph(f"{label}: {values.get(key, '')}")
        place(paragraph._p)
        _style_paragraph(paragraph, language=plan.language)
    for section in plan.sections:
        heading = document.add_paragraph(section.heading)
        place(heading._p)
        _style_paragraph(heading, language=plan.language, heading=True)
        for block in section.blocks:
            if block.type in {"paragraph", "note"}:
                paragraph = document.add_paragraph(block.text or "")
                place(paragraph._p)
                _style_paragraph(paragraph, language=plan.language)
            elif block.type in {"bullet_list", "numbered_list"}:
                for index, item in enumerate(block.items, 1):
                    prefix = "• " if block.type == "bullet_list" else f"{index}. "
                    paragraph = document.add_paragraph(prefix + item)
                    place(paragraph._p)
                    _style_paragraph(paragraph, language=plan.language)
            else:
                table = document.add_table(rows=1, cols=len(block.headers))
                place(table._tbl)
                table.style = "Table Grid"
                if plan.language == "ar":
                    table.table_direction = WD_TABLE_DIRECTION.RTL
                for column, header in enumerate(block.headers):
                    table.rows[0].cells[column].text = header
                for row_data in block.rows:
                    cells = table.add_row().cells
                    for column, value in enumerate(row_data):
                        cells[column].text = value
                for row_index, row in enumerate(table.rows):
                    trpr = row._tr.get_or_add_trPr()
                    trpr.append(OxmlElement("w:cantSplit"))
                    for cell in row.cells:
                        for paragraph in cell.paragraphs:
                            _style_paragraph(paragraph, language=plan.language)
                            for run in paragraph.runs:
                                run.font.bold = row_index == 0
