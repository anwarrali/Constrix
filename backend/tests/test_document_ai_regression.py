"""Regression coverage for the Naples PDF/XLSX Document AI workflow."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.rag.answering import AnswerService, _citations_from
from app.services.rag.pdf_text import extract_pages as extract_pdf_pages
from app.services.rag.retrieval import RetrievedChunk
from app.services.rag.store import ChunkSource, ScoredChunk
from app.services.rag.xlsx_text import extract_workbook
from app.services.rag.xlsx_analysis import answer_workbook
from app.api.rag import _retrieval_limit


FIXTURES = Path(__file__).parent / "fixtures" / "rag"


class ReplyClient:
    def __init__(self, reply: str):
        self.chat = SimpleNamespace(completions=SimpleNamespace(
            create=lambda **_: SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content=reply),
            )]),
        ))


def chunk(content: str, *, page: int = 1, title: str = "Specification") -> RetrievedChunk:
    return RetrievedChunk(
        ScoredChunk(
            chunk_id=uuid4(), source=ChunkSource.from_document(uuid4()),
            page_number=page, chunk_index=0, content=content, score=0.9,
        ),
        title,
    )


def answer(question: str, reply: str, chunks: list[RetrievedChunk]):
    return AnswerService(client=ReplyClient(reply), model="test").answer(question, chunks)


def test_naples_pdf_fixture_contains_the_expected_basic_facts():
    pages = extract_pdf_pages(FIXTURES / "Naples_Villa_Engineering_Specifications.pdf")
    text = "\n".join(page.text for page in pages)
    for expected in (
        "Naples Villa", "Naples, Italy", "320", "2 floors", "C30/37",
        "NV-RES-2026-017", "September 30, 2027",
    ):
        assert expected in text


def test_xlsx_fixture_extracts_sheets_rows_formulas_values_and_provenance():
    workbook = extract_workbook(FIXTURES / "Naples_Villa_BOQ_and_Schedule.xlsx")
    text = "\n".join(page.text for page in workbook.pages)
    assert workbook.sheet_names == ["Summary", "BOQ", "Materials", "Schedule"]
    assert workbook.formula_cells == 5
    assert "Foundations" in text and "120000" in text
    assert "326600" in text and "formula =SUM(E2:E5)" in text
    assert "Project Completion" in text and "2027-10-15" in text
    assert "80 mm mineral wool" in text and "Uw 1.8" in text
    assert '[Sheet "BOQ" | Cells A2:F2]' in text


def test_formula_text_is_never_evaluated_when_no_cached_value_exists(tmp_path):
    from openpyxl import Workbook

    path = tmp_path / "untrusted-formula.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Inputs"
    sheet.append(["Description", "Value"])
    sheet.append(["External request", '=WEBSERVICE("https://invalid.example")'])
    workbook.save(path)

    extracted = extract_workbook(path)
    text = extracted.pages[0].text
    assert 'formula =WEBSERVICE("https://invalid.example")' in text
    assert "cached value unavailable" in text


def test_unrelated_numeric_disagreement_no_longer_blocks_a_basic_fact():
    chunks = [
        chunk("Project Name is Naples Villa."),
        chunk("Concrete strength is C30/37.\nConcrete strength is C25/30."),
    ]
    result = answer("What is the project name?", "Project Name is Naples Villa [1].", chunks)
    assert result.found is True
    assert result.outcome == "SUPPORTED_EXCERPTS"


def test_relevant_conflict_is_precise_and_cites_both_sources():
    chunks = [
        chunk("The required concrete strength class is C30/37.", title="PDF"),
        chunk('[Sheet "Materials" | Cells A3:D3] Material=Structural concrete; Specification=C25/30; Quantity=240; Unit=m³', title="XLSX"),
    ]
    result = answer(
        "What concrete strength is required?",
        "The required concrete strength class is C30/37 [1].",
        chunks,
    )
    assert result.found is False
    assert result.outcome == "CONFLICTING_EVIDENCE"
    assert "Concrete strength" in result.answer
    assert "C30/37" in result.answer and "C25/30" in result.answer
    assert [citation.title for citation in result.citations] == ["PDF", "XLSX"]


def test_named_property_stays_precise_even_when_the_question_says_conflicting():
    chunks = [
        chunk("Concrete strength C30/37. Insulation thickness 120 mm.", title="PDF"),
        chunk("Concrete strength C25/30. Insulation thickness 80 mm.", title="XLSX"),
    ]
    result = answer(
        "Compare the conflicting concrete strength requirements.",
        "Concrete strength C30/37 [1].",
        chunks,
    )
    assert result.outcome == "CONFLICTING_EVIDENCE"
    assert "- Concrete strength:" in result.answer
    assert "- Insulation thickness:" not in result.answer


def test_project_conflict_review_detects_all_expected_naples_differences():
    chunks = [
        chunk(
            "Concrete strength C30/37.\nInsulation thickness 120 mm.\n"
            "Window thermal transmittance Uw 1.4.\nCompletion date September 30, 2027.",
            title="PDF",
        ),
        chunk(
            "Concrete strength C25/30.\nInsulation thickness 80 mm.\n"
            "Window thermal transmittance Uw 1.8.\nCompletion date October 15, 2027.",
            title="XLSX",
        ),
    ]
    result = answer(
        "What conflicts or discrepancies exist between the project documents?",
        "Concrete strength C30/37 [1].",
        chunks,
    )
    assert result.outcome == "CONFLICTING_EVIDENCE"
    for label in ("Concrete strength", "Insulation thickness", "Window Uw", "Completion date"):
        assert label in result.answer


def test_spreadsheet_citation_exposes_sheet_and_cell_range():
    evidence = chunk(
        '[Sheet "BOQ" | Cells A2:F2] Item=Foundations; Quantity=1; Cost (EUR)=120000',
        page=2,
        title="BOQ",
    )
    [citation] = _citations_from([evidence])
    assert citation.page == 2
    assert citation.sheet == "BOQ"
    assert citation.cell_range == "A2:F2"


def test_a_sheet_prefixed_excerpt_is_plain_evidence_not_misread_as_json():
    evidence = chunk(
        '[Sheet "BOQ" | Cells A7:E7] Item=TOTAL PROJECT COST; Cost (EUR)=326600',
        page=2,
        title="BOQ",
    )
    result = answer(
        "What is the total project cost?",
        '[Sheet "BOQ" | Cells A7:E7] Item=TOTAL PROJECT COST; Cost (EUR)=326600 [1]',
        [evidence],
    )
    assert result.found is True
    assert result.outcome == "SUPPORTED_EXCERPTS"


def test_a_verbatim_value_excerpt_does_not_require_the_whole_source_sentence():
    evidence = chunk(
        "Approximate gross floor area is 320 m2 (ground floor 180 m2; first floor 140 m2)."
    )
    result = answer("What is the total floor area?", "320 m2 [1]", [evidence])
    assert result.found is True
    assert result.outcome == "SUPPORTED_EXCERPTS"


def test_structured_answer_drops_an_overcitation_that_does_not_support_the_quote():
    result = answer(
        "What is the completion date?",
        '{"claims":[{"quote":"30 September 2027","citations":[1,2]}]}',
        [
            chunk("Target practical completion: 30 September 2027.", page=3),
            chunk("Foundation works complete: 20 March 2027.", page=2),
        ],
    )
    assert result.found is True
    assert result.verified is True
    assert result.answer == "30 September 2027 [1]"
    assert [citation.page for citation in result.citations] == [3]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What is the project name?", "RESIDENTIAL VILLA"),
        ("What is the project location?", "site in Naples, Campania, Italy"),
        ("What is the project ID?", "NV-RES-2026-017"),
        ("What is the total floor area?", "320 m2"),
        ("How many floors does the villa have?", "two-storey"),
        ("What concrete strength is specified?", "C30/37"),
    ],
)
def test_basic_pdf_facts_are_extracted_verbatim_without_answer_model(question, expected):
    evidence = chunk(
        "RESIDENTIAL VILLA\n"
        "Project ID: NV-RES-2026-017\n"
        "Proposed new two-storey detached residential villa on a hypothetical site in Naples, Campania, Italy.\n"
        "Approximate gross floor area is 320 m2.\n"
        "Concrete: Use minimum C30/37 for reinforced concrete foundations."
    )

    class MustNotBeCalled:
        @property
        def chat(self):
            raise AssertionError("plain facts must not call the answering model")

    result = AnswerService(client=MustNotBeCalled(), model="unused").answer(question, [evidence])
    assert result.found is True
    assert result.verified is True
    assert expected in result.answer
    assert result.citations[0].page == 1


def test_missing_passport_number_abstains_without_answer_model():
    evidence = chunk("RESIDENTIAL VILLA\nProject ID: NV-RES-2026-017")

    class MustNotBeCalled:
        @property
        def chat(self):
            raise AssertionError("sensitive missing identifiers must not call the answering model")

    result = AnswerService(client=MustNotBeCalled(), model="unused").answer(
        "What is the villa owner's passport number?", [evidence]
    )
    assert result.found is False
    assert result.verified is True
    assert result.outcome == "INSUFFICIENT_EVIDENCE"


def test_xlsx_analytical_questions_are_computed_from_cached_cells_with_provenance():
    path = FIXTURES / "Naples_Villa_BOQ_and_Schedule.xlsx"

    sheets = answer_workbook(path, "Which worksheets are available?")
    assert sheets is not None
    assert all(name in sheets.answer for name in ("Summary", "BOQ", "Materials", "Schedule"))
    assert len(sheets.evidence) == 4

    total = answer_workbook(path, "What is the total estimated construction cost?")
    assert total is not None and "326600" in total.answer
    assert total.evidence[0].sheet == "BOQ"
    assert total.evidence[0].cell_range == "D7:E7"

    maximum = answer_workbook(path, "Which BOQ item has the highest total cost?")
    assert maximum is not None
    assert "Foundations" in maximum.answer and "120000" in maximum.answer
    assert maximum.evidence[0].cell_range == "A2:F2"

    schedule = answer_workbook(path, "What are the scheduled start and completion dates?")
    assert schedule is not None
    assert "2026-02-01" in schedule.answer and "2027-10-15" in schedule.answer

    materials = answer_workbook(path, "What materials are listed?")
    assert materials is not None
    assert "External wall insulation" in materials.answer


def test_conflict_review_uses_a_bounded_broader_retrieval_in_english_and_arabic():
    assert _retrieval_limit("What conflicts exist between these documents?") >= 20
    assert _retrieval_limit("ما هي التعارضات بين المستندات؟") >= 20
    assert _retrieval_limit("Compare the concrete requirements.") >= 20
    assert _retrieval_limit("What is the project name?") is None
