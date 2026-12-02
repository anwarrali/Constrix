"""Deterministic, read-only answers for common spreadsheet questions.

Vector retrieval is useful for locating rows, but it cannot prove a maximum,
minimum, or total over a table.  This module handles the small set of table
operations the document assistant advertises.  It reads cached workbook
values only; formulas are never evaluated and external links are never
followed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.services.rag.pdf_text import DocumentTextError
from app.services.rag.xlsx_text import extract_workbook


@dataclass(frozen=True)
class SpreadsheetEvidence:
    sheet: str
    page: int
    cell_range: str
    snippet: str


@dataclass(frozen=True)
class SpreadsheetAnswer:
    answer: str
    evidence: tuple[SpreadsheetEvidence, ...]
    outcome: str


class SpreadsheetAnalysisError(Exception):
    """A recognized spreadsheet question could not be answered safely."""


def _normal(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def _display(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return format(value, ".15g")
    return " ".join(str(value).split())


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = re.sub(r"[^0-9,.-]", "", value).replace(",", "")
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None
    return None


def _question_kind(question: str) -> str | None:
    text = _normal(question)
    if re.search(r"\b(?:worksheets?|sheets?|tabs?)\b|(?:أوراق|صفحات العمل)", text):
        return "SHEETS"
    if re.search(r"\b(?:highest|largest|maximum|max)\b|(?:أعلى|أكبر)", text) and re.search(
        r"\b(?:cost|total|amount|boq)\b|(?:تكلفة|إجمالي|الكميات)", text
    ):
        return "MAX_COST"
    if re.search(r"\b(?:total|estimated)\b|(?:إجمالي|تقدير)", text) and re.search(
        r"\b(?:cost|amount|boq|construction)\b|(?:تكلفة|الكميات|الإنشاء)", text
    ):
        return "TOTAL_COST"
    if re.search(r"\b(?:start|commencement)\b|(?:بدء|بداية)", text) and re.search(
        r"\b(?:completion|finish|end|schedule|date)\b|(?:إنجاز|نهاية|جدول|تاريخ)", text
    ):
        return "SCHEDULE_RANGE"
    if re.search(r"\b(?:materials?|systems?)\b|(?:مواد|أنظمة)", text):
        return "MATERIALS"
    return None


def _header_map(values: Iterable[object]) -> dict[str, int]:
    return {_normal(value): index for index, value in enumerate(values) if _normal(value)}


def _find_column(headers: dict[str, int], *needles: str) -> int | None:
    for header, index in headers.items():
        if any(needle in header for needle in needles):
            return index
    return None


def _sheet_rows(sheet) -> list[tuple]:
    return [tuple(row) for row in sheet.iter_rows(values_only=False)]


def _table(sheet):
    rows = _sheet_rows(sheet)
    for offset, row in enumerate(rows[:20]):
        values = [cell.value for cell in row]
        headers = _header_map(values)
        if len(headers) >= 2:
            yield rows, offset, headers


def _cost_table(workbook):
    candidates = []
    for page, sheet in enumerate(workbook.worksheets, start=1):
        for rows, header_offset, headers in _table(sheet):
            total_column = _find_column(headers, "total", "amount", "cost")
            if total_column is None:
                continue
            description_column = _find_column(headers, "description", "item", "material", "system")
            id_column = _find_column(headers, "boq id", "item id", "id")
            candidates.append(
                (sheet, page, rows, header_offset, total_column, description_column, id_column)
            )
    if not candidates:
        raise SpreadsheetAnalysisError("No table with a numeric total column was found")
    return candidates[0]


def _sheet_answer(workbook) -> SpreadsheetAnswer:
    names = workbook.sheetnames
    evidence = []
    for page, sheet in enumerate(workbook.worksheets, start=1):
        first = next(sheet.iter_rows(min_row=1, max_row=1), ())
        end = get_column_letter(max(1, len(first)))
        evidence.append(SpreadsheetEvidence(
            sheet=sheet.title,
            page=page,
            cell_range=f"A1:{end}1",
            snippet=f'Worksheet "{sheet.title}"',
        ))
    return SpreadsheetAnswer(
        answer="Worksheets: " + "; ".join(names),
        evidence=tuple(evidence),
        outcome="SUPPORTED_METADATA",
    )


def _total_answer(workbook) -> SpreadsheetAnswer:
    sheet, page, rows, header_offset, total_col, _, _ = _cost_table(workbook)
    item_values: list[tuple[int, float]] = []
    summaries: list[tuple[int, int, float]] = []
    for row_index, row in enumerate(rows[header_offset + 1 :], start=header_offset + 2):
        if total_col >= len(row):
            continue
        value = _number(row[total_col].value)
        if value is None:
            continue
        labels = " ".join(_normal(cell.value) for cell in row[:total_col])
        if "contingency" in labels:
            # An allowance contributes to a following estimate/grand total;
            # it is not itself the requested total.
            continue
        if re.search(r"\bgrand total\b|\bestimat(?:e|ed)\b|\btotal project cost\b", labels):
            summaries.append((4, row_index, value))
        elif re.search(r"\btotal\b", labels):
            summaries.append((3, row_index, value))
        elif "direct cost" in labels:
            summaries.append((2, row_index, value))
        else:
            item_values.append((row_index, value))
    if summaries:
        _, row_index, total = max(summaries, key=lambda item: (item[0], item[1]))
        start = max(1, total_col)
        cell_range = f"{get_column_letter(start)}{row_index}:{get_column_letter(total_col + 1)}{row_index}"
        method = "cached workbook total"
    elif item_values:
        total = sum(value for _, value in item_values)
        first, last = item_values[0][0], item_values[-1][0]
        cell_range = f"{get_column_letter(total_col + 1)}{first}:{get_column_letter(total_col + 1)}{last}"
        method = "sum of stored item totals"
    else:
        raise SpreadsheetAnalysisError("The total column contained no stored numeric values")
    rendered = format(total, ".15g")
    return SpreadsheetAnswer(
        answer=f"Total estimated construction cost: EUR {rendered} ({method}).",
        evidence=(SpreadsheetEvidence(sheet.title, page, cell_range, f"Total EUR={rendered}"),),
        outcome="SUPPORTED_CALCULATION",
    )


def _maximum_answer(workbook) -> SpreadsheetAnswer:
    sheet, page, rows, header_offset, total_col, description_col, id_col = _cost_table(workbook)
    candidates = []
    for row_index, row in enumerate(rows[header_offset + 1 :], start=header_offset + 2):
        if total_col >= len(row):
            continue
        value = _number(row[total_col].value)
        if value is None:
            continue
        labels = " ".join(_normal(cell.value) for cell in row[:total_col])
        if re.search(
            r"\bgrand total\b|\bestimat(?:e|ed)\b|\btotal\b|\bdirect cost\b|\bcontingency\b",
            labels,
        ):
            continue
        description = (
            _display(row[description_col].value)
            if description_col is not None and description_col < len(row)
            else ""
        )
        item_id = (
            _display(row[id_col].value)
            if id_col is not None and id_col < len(row)
            else ""
        )
        if description or item_id:
            candidates.append((value, row_index, item_id, description, len(row)))
    if not candidates:
        raise SpreadsheetAnalysisError("No BOQ item rows with stored totals were found")
    value, row_index, item_id, description, width = max(candidates, key=lambda item: item[0])
    rendered = format(value, ".15g")
    label = " — ".join(part for part in (item_id, description) if part)
    return SpreadsheetAnswer(
        answer=f"Highest-cost BOQ item: {label}; EUR {rendered}.",
        evidence=(SpreadsheetEvidence(
            sheet.title,
            page,
            f"A{row_index}:{get_column_letter(width)}{row_index}",
            f"{label}; Total EUR={rendered}",
        ),),
        outcome="SUPPORTED_CALCULATION",
    )


def _as_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _schedule_answer(workbook) -> SpreadsheetAnswer:
    for page, sheet in enumerate(workbook.worksheets, start=1):
        for rows, header_offset, headers in _table(sheet):
            start_col = _find_column(headers, "start", "commencement")
            finish_col = _find_column(headers, "finish", "completion", "end")
            if start_col is not None and finish_col is not None:
                starts: list[tuple[int, datetime]] = []
                finishes: list[tuple[int, datetime]] = []
                for row_index, row in enumerate(rows[header_offset + 1 :], start=header_offset + 2):
                    if start_col < len(row) and (value := _as_datetime(row[start_col].value)):
                        starts.append((row_index, value))
                    if finish_col < len(row) and (value := _as_datetime(row[finish_col].value)):
                        finishes.append((row_index, value))
                if starts and finishes:
                    start_row, start = min(starts, key=lambda item: item[1])
                    finish_row, finish = max(finishes, key=lambda item: item[1])
                    cell_range = (
                        f"{get_column_letter(start_col + 1)}{start_row}:"
                        f"{get_column_letter(finish_col + 1)}{finish_row}"
                    )
                    return SpreadsheetAnswer(
                        answer=(
                            f"Scheduled start: {start.date().isoformat()}; "
                            f"completion: {finish.date().isoformat()}."
                        ),
                        evidence=(SpreadsheetEvidence(
                            sheet.title, page, cell_range,
                            f"Start={start.date().isoformat()}; Finish={finish.date().isoformat()}",
                        ),),
                        outcome="SUPPORTED_CALCULATION",
                    )

            # A milestone schedule often stores one date column and names the
            # boundary in another row ("Start", "Project Completion").  It is
            # still deterministic; there is simply no separate Finish column.
            milestone_col = _find_column(headers, "milestone", "activity", "task")
            date_col = _find_column(headers, "planned date", "date")
            if milestone_col is not None and date_col is not None:
                start_item = None
                finish_item = None
                for row_index, row in enumerate(rows[header_offset + 1 :], start=header_offset + 2):
                    if max(milestone_col, date_col) >= len(row):
                        continue
                    label = _normal(row[milestone_col].value)
                    value = _as_datetime(row[date_col].value)
                    if value is None:
                        continue
                    if start_item is None and re.search(r"\b(?:start|commencement)\b", label):
                        start_item = (row_index, value)
                    if re.search(r"\b(?:completion|finish|handover|end)\b", label):
                        finish_item = (row_index, value)
                if start_item and finish_item:
                    start_row, start = start_item
                    finish_row, finish = finish_item
                    return SpreadsheetAnswer(
                        answer=(
                            f"Scheduled start: {start.date().isoformat()}; "
                            f"completion: {finish.date().isoformat()}."
                        ),
                        evidence=(SpreadsheetEvidence(
                            sheet.title,
                            page,
                            f"{get_column_letter(milestone_col + 1)}{start_row}:"
                            f"{get_column_letter(date_col + 1)}{finish_row}",
                            f"Start={start.date().isoformat()}; Finish={finish.date().isoformat()}",
                        ),),
                        outcome="SUPPORTED_CALCULATION",
                    )
    raise SpreadsheetAnalysisError("No schedule table with stored start and finish dates was found")


def _materials_answer(workbook) -> SpreadsheetAnswer:
    for page, sheet in enumerate(workbook.worksheets, start=1):
        for rows, header_offset, headers in _table(sheet):
            material_col = _find_column(headers, "material / system", "material", "system")
            if material_col is None:
                continue
            values: list[tuple[int, str]] = []
            for row_index, row in enumerate(rows[header_offset + 1 :], start=header_offset + 2):
                if material_col < len(row) and row[material_col].value is not None:
                    rendered = _display(row[material_col].value)
                    if rendered and rendered not in {value for _, value in values}:
                        values.append((row_index, rendered))
            if values:
                shown = values[:50]
                return SpreadsheetAnswer(
                    answer="Materials/systems: " + "; ".join(value for _, value in shown),
                    evidence=(SpreadsheetEvidence(
                        sheet.title,
                        page,
                        f"{get_column_letter(material_col + 1)}{shown[0][0]}:"
                        f"{get_column_letter(material_col + 1)}{shown[-1][0]}",
                        "; ".join(value for _, value in shown),
                    ),),
                    outcome="SUPPORTED_METADATA",
                )
    return SpreadsheetAnswer(
        answer="No dedicated material/system column was found in the workbook.",
        evidence=(),
        outcome="INSUFFICIENT_EVIDENCE",
    )


def answer_workbook(path: str | Path, question: str) -> SpreadsheetAnswer | None:
    """Answer a recognized structured question, or return ``None`` for RAG."""
    kind = _question_kind(question)
    if kind is None:
        return None

    path = Path(path)
    # Reuse the same bounded archive and size checks as ingestion before a
    # second parser pass performs deterministic table operations.
    try:
        extract_workbook(path)
        workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except DocumentTextError:
        raise
    except Exception as error:
        raise SpreadsheetAnalysisError(f"The workbook could not be analyzed: {error}") from error

    try:
        handlers = {
            "SHEETS": _sheet_answer,
            "TOTAL_COST": _total_answer,
            "MAX_COST": _maximum_answer,
            "SCHEDULE_RANGE": _schedule_answer,
            "MATERIALS": _materials_answer,
        }
        return handlers[kind](workbook)
    finally:
        workbook.close()
