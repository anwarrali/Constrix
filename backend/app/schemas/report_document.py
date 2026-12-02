"""Bounded, editable semantic plan for adaptive site reports."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ReportBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["paragraph", "bullet_list", "numbered_list", "table", "key_value_summary", "note"]
    text: str | None = Field(default=None, max_length=6000)
    items: list[str] = Field(default_factory=list, max_length=30)
    headers: list[str] = Field(default_factory=list, max_length=8)
    rows: list[list[str]] = Field(default_factory=list, max_length=50)
    source_references: list[str] = Field(default_factory=list, max_length=20)
    uncertainty: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def valid_content(self):
        if self.type in {"paragraph", "note"} and not (self.text or "").strip():
            raise ValueError("Text block is empty")
        if self.type in {"bullet_list", "numbered_list"} and not self.items:
            raise ValueError("List block is empty")
        if self.type in {"table", "key_value_summary"}:
            if not self.headers or not self.rows or any(len(row) != len(self.headers) for row in self.rows):
                raise ValueError("Table dimensions are invalid")
        if any(len(cell) > 2000 for row in self.rows for cell in row):
            raise ValueError("Table cell is too long")
        if any(len(item) > 2000 for item in self.items):
            raise ValueError("List item is too long")
        if any(len(reference) > 500 for reference in self.source_references):
            raise ValueError("Source reference is too long")
        if any(len(header) > 120 for header in self.headers):
            raise ValueError("Table header is too long")
        return self


class ReportSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    heading: str = Field(min_length=1, max_length=180)
    blocks: list[ReportBlock] = Field(min_length=1, max_length=20)


class ReportDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1", pattern=r"^1$")
    language: Literal["ar", "en"]
    direction: Literal["rtl", "ltr"]
    title: str = Field(min_length=1, max_length=180)
    subtitle: str | None = Field(default=None, max_length=240)
    sections: list[ReportSection] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def valid_direction(self):
        if self.direction != ("rtl" if self.language == "ar" else "ltr"):
            raise ValueError("Document direction and language disagree")
        total = len(self.title) + len(self.subtitle or "")
        for section in self.sections:
            total += len(section.heading)
            for block in section.blocks:
                total += len(block.text or "")
                total += sum(map(len, block.items + block.headers + block.source_references))
                total += sum(len(cell) for row in block.rows for cell in row)
        if total > 40000:
            raise ValueError("Report document is too long")
        return self
