"""Data models for parsed document structures."""

from __future__ import annotations

import json
import pprint
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


class Metadata(BaseModel):
    """Article-level bibliographic metadata."""

    doi: Optional[str] = None
    title: Optional[str] = None
    journal: Optional[str] = None
    date: Optional[str] = None
    author_list: Optional[List[str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doi": self.doi,
            "title": self.title,
            "journal": self.journal,
            "date": self.date,
            "author_list": self.author_list,
        }


class Paragraph(BaseModel):
    """A single parsed paragraph or structural element (text/table/figure)."""

    idx: Union[int, str]
    type: str
    classification: Optional[Any] = None
    content: str
    clean_text: Optional[str] = None
    data: Optional[List[Any]] = None
    include_properties: Optional[Any] = None
    intermediate_step: Dict[str, Any] = Field(default_factory=dict)

    def merge(self, other: "Paragraph", merge_idx: bool = False) -> None:
        """Merge a short paragraph into this one."""
        if merge_idx:
            self.idx = f"{self.idx}, {other.idx}"
        self.content += other.content
        if self.clean_text and other.clean_text:
            self.clean_text += "\n\n" + other.clean_text

        if isinstance(other.data, list):
            if isinstance(self.data, list):
                self.data += other.data
            else:
                self.data = other.data

    def has_data(self) -> bool:
        return bool(self.data) and self.data != "None"

    def to_json(self, filepath: str) -> None:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.model_dump(), f, ensure_ascii=False, indent=2)

    def print(self) -> None:
        print(
            f"Idx : {self.idx}\n"
            f"Type : {self.type}\n"
            f"Classification: {self.classification}\n"
            f"Content: \n{self.clean_text}\n"
            f"Include Properties : {self.include_properties}\n"
            f"Data :\n{pprint.pformat(self.data, sort_dicts=False)}"
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Paragraph":
        return cls(
            idx=data["idx"],
            type=data["type"],
            classification=data.get("classification"),
            content=data["content"],
            clean_text=data.get("clean_text"),
            data=data.get("data"),
            include_properties=data.get("include_properties"),
            intermediate_step=data.get("intermediate_step", {}),
        )


class Elements(Sequence, BaseModel):
    """A lightweight sequence wrapper around a list of Paragraphs."""

    elements: List[Paragraph]

    def __getitem__(self, idx: int) -> Paragraph:
        return self.elements[idx]

    def __len__(self) -> int:
        return len(self.elements)

    def __bool__(self) -> bool:
        return bool(self.elements)

    def append(self, para: Paragraph) -> None:
        self.elements.append(para)

    def get_texts(self) -> List[Paragraph]:
        return [e for e in self.elements if e.type == "text"]

    def get_tables(self) -> List[Paragraph]:
        return [e for e in self.elements if e.type == "table"]

    def get_figures(self) -> List[Paragraph]:
        return [e for e in self.elements if e.type == "figure"]

    def to_dict(self) -> List[Dict[str, Any]]:
        return [para.model_dump() for para in self.elements]

    def to_json(self, filepath: str) -> None:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def empty(cls) -> "Elements":
        return cls(elements=[])

    @classmethod
    def from_dict(cls, data: List[Dict[str, Any]]) -> "Elements":
        return cls(elements=[Paragraph.from_dict(d) for d in data])

    @classmethod
    def from_json(cls, filepath: str) -> "Elements":
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)


class DocumentBlock(BaseModel):
    """A standardised block ready for JSON serialisation."""

    idx: str
    type: str
    content: str
    table: Optional[Dict[str, Any]] = None
    figure: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {"idx": self.idx, "type": self.type, "content": self.content}
        if self.table:
            data["table"] = self.table
        if self.figure:
            data["figure"] = self.figure
        if self.metadata:
            data["metadata"] = self.metadata
        return data


class StructuredDocument(BaseModel):
    """A fully parsed article with metadata and content blocks."""

    metadata: Metadata
    blocks: List[DocumentBlock]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metadata": self.metadata.to_dict(),
            "blocks": [block.to_dict() for block in self.blocks],
        }

    def to_json(self, path: Path) -> None:
        with path.open("w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
