"""Adaptive report contract and Word output regressions (mocked semantic model)."""

from io import BytesIO
import struct
import zlib
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from docx import Document
from docx.enum.table import WD_TABLE_DIRECTION
from docx.shared import Pt, RGBColor

from app.schemas.report_document import ReportBlock, ReportDocument, ReportSection
from app.schemas.voice_command import VoiceUpdateSaveRequest
from app.services.adaptive_report_planner import plan_report
from app.services.site_report_docx import render_report_docx, validate_docx_template


SCENARIOS = [
    ("First floor electrical installation finished; second floor continues.", "en", "paragraph"),
    ("HVAC duct conflicts with the second-floor beam; MEP approval is pending.", "en", "paragraph"),
    ("Ground floor painting complete; first floor electrical 80%; third floor plumbing delayed.", "en", "table"),
    ("During the visit, the contractor proposed a route change, then the engineer requested a drawing.", "en", "paragraph"),
    ("Inspect beam B12; notify MEP engineer; request revised shop drawing.", "en", "bullet_list"),
    ("صبّينا سقف الطابق الأول، والطابق الثاني لسه قيد العمل.", "ar", "paragraph"),
    ("في تعارض بين duct التكييف والجسر B7، ولسه موافقة MEP معلقة.", "ar", "paragraph"),
    ("الدهان في الأرضي خلص، الكهرباء بالأول 80%، والسباكة بالثالث متأخرة.", "ar", "table"),
    ("Actually I meant the third floor, not the second floor.", "en", "paragraph"),
    ("The contractor said the material may arrive tomorrow, but delivery is unconfirmed.", "en", "paragraph"),
    ("No work description was provided beyond the project name.", "en", "paragraph"),
    ("The independent project has no company association; excavation inspection was recorded.", "en", "paragraph"),
    ("Company project: concrete pour 12 m³ at grid C4, subject to inspection.", "en", "paragraph"),
    ("تم رصد crack عند العمود C3، ولم يتم تأكيد السبب بعد.", "ar", "paragraph"),
    ("The crew installed 12 pipes; three valves remain pending; inspect supports tomorrow.", "en", "table"),
]


@pytest.mark.parametrize("transcript,language,block_type", SCENARIOS)
def test_planner_accepts_traceable_bounded_document(transcript, language, block_type):
    block = ReportBlock(
        type=block_type,
        text=transcript if block_type == "paragraph" else None,
        items=[transcript] if block_type == "bullet_list" else [],
        headers=["Area", "Observation"] if block_type == "table" else [],
        rows=[["Site", transcript]] if block_type == "table" else [],
        source_references=[transcript],
    )
    plan = ReportDocument(
        language=language, direction="rtl" if language == "ar" else "ltr",
        title="تقرير موقع" if language == "ar" else "Site report",
        sections=[ReportSection(heading="Observations", blocks=[block])],
    )
    client = Mock()
    client.responses.parse.return_value = SimpleNamespace(output_parsed=plan)
    assert plan_report(transcript, language, client=client) == plan
    assert client.responses.parse.call_count == 1


def test_planner_rejects_untraceable_reference():
    plan = ReportDocument(language="en", direction="ltr", title="Site report", sections=[
        ReportSection(heading="Work", blocks=[ReportBlock(
            type="paragraph", text="Work completed", source_references=["not in source"],
        )]),
    ])
    client = Mock()
    client.responses.parse.return_value = SimpleNamespace(output_parsed=plan)
    with pytest.raises(Exception, match="untraceable"):
        plan_report("Work completed", "en", client=client)


def test_review_accepts_a_long_transcript_without_truncating_it():
    transcript = "beam B7 observed. " * 700
    request = VoiceUpdateSaveRequest(transcript=transcript, row_version=1)
    assert request.transcript == transcript


@pytest.mark.parametrize("language", ["ar", "en"])
def test_adaptive_docx_is_monochrome_editable_and_directional(language):
    plan = ReportDocument(language=language, direction="rtl" if language == "ar" else "ltr",
        title="تقرير فني" if language == "ar" else "Technical report",
        sections=[ReportSection(heading="Observation", blocks=[
            ReportBlock(type="paragraph", text="HVAC route conflicts with beam B7."),
            ReportBlock(type="bullet_list", items=["MEP approval is pending."]),
            ReportBlock(type="table", headers=["Area", "Status"], rows=[["Floor 2", "Pending"]]),
        ])])
    output = render_report_docx(None, {
        "project_name": "Tower", "report_date": "2026-11-16", "engineer_name": "Rana",
    }, language=language, report_document=plan.model_dump())
    document = Document(BytesIO(output))
    assert plan.title in [paragraph.text for paragraph in document.paragraphs]
    assert document.tables[0].cell(1, 1).text == "Pending"
    assert document.tables[0].table_direction == WD_TABLE_DIRECTION.RTL if language == "ar" else document.tables[0].table_direction in {None, WD_TABLE_DIRECTION.LTR}
    for paragraph in document.paragraphs:
        for run in paragraph.runs:
            assert run.font.color.rgb == RGBColor(0, 0, 0)
            assert run.font.size in {Pt(12), Pt(16)}


def test_branded_body_marker_preserves_header_and_footer():
    shell = Document()
    shell.sections[0].header.paragraphs[0].text = "Company brand"
    def png_chunk(kind: bytes, content: bytes) -> bytes:
        return struct.pack(">I", len(content)) + kind + content + struct.pack(">I", zlib.crc32(kind + content))
    logo = (b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00"))
        + png_chunk(b"IEND", b""))
    shell.sections[0].header.paragraphs[0].add_run().add_picture(BytesIO(logo))
    shell.sections[0].footer.paragraphs[0].text = "Contact"
    shell.add_paragraph("{{report_body}}")
    source = BytesIO(); shell.save(source)
    assert "report_body" in validate_docx_template(source.getvalue())
    plan = ReportDocument(language="en", direction="ltr", title="Site report", sections=[
        ReportSection(heading="Progress", blocks=[ReportBlock(type="paragraph", text="Electrical work complete.")]),
    ])
    output = render_report_docx(source.getvalue(), {"project_name": "Tower", "report_date": "2026-11-16", "engineer_name": "Rana"}, report_document=plan)
    document = Document(BytesIO(output))
    assert document.sections[0].header.paragraphs[0].text == "Company brand"
    assert document.sections[0].footer.paragraphs[0].text == "Contact"
    assert "Electrical work complete." in [paragraph.text for paragraph in document.paragraphs]
    with ZipFile(BytesIO(output)) as archive:
        assert any(name.startswith("word/media/") for name in archive.namelist())


def test_legacy_company_template_keeps_placeholders_and_adaptive_details():
    legacy = Document()
    legacy.sections[0].header.paragraphs[0].text = "{{company_name}}"
    legacy.add_paragraph("Project: {{project_name}}")
    source = BytesIO(); legacy.save(source)
    plan = ReportDocument(language="en", direction="ltr", title="Technical report", sections=[
        ReportSection(heading="Conflict", blocks=[ReportBlock(
            type="paragraph", text="HVAC duct conflicts with beam B7; MEP approval is pending.",
        )]),
    ])
    output = render_report_docx(source.getvalue(), {
        "company_name": "Builder Ltd", "project_name": "Tower",
        "report_date": "2026-11-16", "engineer_name": "Rana",
    }, report_document=plan)
    document = Document(BytesIO(output))
    assert document.sections[0].header.paragraphs[0].text == "Builder Ltd"
    assert "Project: Tower" in [paragraph.text for paragraph in document.paragraphs]
    assert "HVAC duct conflicts with beam B7; MEP approval is pending." in [paragraph.text for paragraph in document.paragraphs]
