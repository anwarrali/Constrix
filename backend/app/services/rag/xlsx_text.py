"""Bounded, non-evaluating text extraction for Excel workbooks.

Each non-empty worksheet row becomes one evidence line.  The line carries its
sheet and exact cell range so a chunk remains auditable after token chunking.
Formula text is preserved, while the value is read only from the workbook's
cached result; this module never evaluates formulas or follows external links.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.services.ingestion import archives
from app.services.ingestion.errors import IngestionRejected
from app.services.rag.pdf_text import DocumentTextError, PageText

MAX_SHEETS = 100
MAX_ROWS_PER_SHEET = 50_000
MAX_COLUMNS_PER_SHEET = 256
MAX_NONEMPTY_CELLS = 250_000
MAX_TEXT_CHARACTERS = 4_000_000


@dataclass(frozen=True)
class WorkbookText:
    pages: list[PageText]
    sheet_names: list[str]
    nonempty_cells: int
    formula_cells: int


def _display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (float, Decimal)):
        return format(value, ".15g")
    return " ".join(str(value).split())


def _guard_archive(path: Path) -> None:
    """Apply the ingestion ZIP-bomb/traversal checks before openpyxl parses it."""
    try:
        archive = archives.open_archive(path)
        with archive:
            archives.inspect(archive)
    except IngestionRejected as error:
        raise DocumentTextError(f"The workbook archive was rejected ({error.code})") from error


def extract_workbook(path: str | Path) -> WorkbookText:
    """Read visible cell evidence without executing formulas or external links."""
    path = Path(path)
    if not path.is_file():
        raise DocumentTextError("The workbook file is missing from storage")
    if path.stat().st_size <= 0:
        raise DocumentTextError("The workbook file is empty")

    _guard_archive(path)
    try:
        from openpyxl import load_workbook
        from openpyxl.utils import get_column_letter
    except ImportError as error:  # pragma: no cover - deployment dependency check
        raise DocumentTextError("Excel support is not installed on this server") from error

    try:
        formulas = load_workbook(
            path, read_only=True, data_only=False, keep_links=False,
        )
        cached = load_workbook(
            path, read_only=True, data_only=True, keep_links=False,
        )
    except Exception as error:
        raise DocumentTextError(f"The workbook could not be read: {error}") from error

    try:
        if len(formulas.sheetnames) > MAX_SHEETS:
            raise DocumentTextError(
                f"The workbook has more than the supported {MAX_SHEETS} worksheets"
            )

        pages: list[PageText] = []
        total_cells = 0
        total_characters = 0
        formula_cells = 0

        for sheet_number, sheet_name in enumerate(formulas.sheetnames, start=1):
            formula_sheet = formulas[sheet_name]
            cached_sheet = cached[sheet_name]

            rows: list[str] = []
            headers: dict[int, str] = {}
            for row_number, (formula_row, cached_row) in enumerate(
                zip(formula_sheet.iter_rows(), cached_sheet.iter_rows()),
                start=1,
            ):
                if row_number > MAX_ROWS_PER_SHEET:
                    raise DocumentTextError(
                        f'Worksheet "{sheet_name}" exceeds the supported {MAX_ROWS_PER_SHEET} rows'
                    )
                values: list[tuple[int, str]] = []
                for column, (formula_cell, cached_cell) in enumerate(
                    zip(formula_row, cached_row), start=1,
                ):
                    if column > MAX_COLUMNS_PER_SHEET:
                        raise DocumentTextError(
                            f'Worksheet "{sheet_name}" exceeds the supported {MAX_COLUMNS_PER_SHEET} columns'
                        )
                    raw = formula_cell.value
                    if raw is None:
                        continue
                    total_cells += 1
                    if total_cells > MAX_NONEMPTY_CELLS:
                        raise DocumentTextError(
                            f"The workbook exceeds the supported {MAX_NONEMPTY_CELLS} non-empty cells"
                        )

                    if isinstance(raw, str) and raw.startswith("="):
                        formula_cells += 1
                        cached_value = _display(cached_cell.value)
                        rendered = (
                            f"{cached_value} (formula {raw})"
                            if cached_value
                            else f"formula {raw} (cached value unavailable)"
                        )
                    else:
                        rendered = _display(raw)
                    if rendered:
                        values.append((column, rendered))

                if not values:
                    continue
                if not headers:
                    headers = {
                        column: value[:120]
                        for column, value in values
                        if value and len(value) <= 120
                    }

                first_column, last_column = values[0][0], values[-1][0]
                start = f"{get_column_letter(first_column)}{row_number}"
                end = f"{get_column_letter(last_column)}{row_number}"
                fields = []
                for column, value in values:
                    label = headers.get(column) if row_number > 1 else None
                    coordinate = f"{get_column_letter(column)}{row_number}"
                    fields.append(f"{label or coordinate}={value}")
                line = f'[Sheet "{sheet_name}" | Cells {start}:{end}] ' + "; ".join(fields)
                total_characters += len(line)
                if total_characters > MAX_TEXT_CHARACTERS:
                    raise DocumentTextError(
                        f"The workbook exceeds the supported {MAX_TEXT_CHARACTERS} extracted characters"
                    )
                rows.append(line)

            if rows:
                pages.append(PageText(page_number=sheet_number, text="\n".join(rows)))

        if not pages:
            raise DocumentTextError("The workbook contained no readable cell values")
        return WorkbookText(
            pages=pages,
            sheet_names=list(formulas.sheetnames),
            nonempty_cells=total_cells,
            formula_cells=formula_cells,
        )
    finally:
        formulas.close()
        cached.close()


def extract_pages(path: str | Path) -> list[PageText]:
    return extract_workbook(path).pages
