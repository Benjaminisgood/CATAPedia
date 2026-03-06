"""Abstract base class for document parsers."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from pathlib import Path
from typing import List, Sequence


class BaseParser(metaclass=ABCMeta):
    """Interface that all adapters must implement.

    Class attributes
    ----------------
    suffix / suffixes:
        File extensions handled by this parser.
    parser:
        BeautifulSoup parser name (e.g. ``"lxml-xml"``, ``"lxml"``).
    content_type:
        One of ``"xml"``, ``"html"``, ``"pdf"``.
    para_tags / table_tags / figure_tags:
        Tag names used during BeautifulSoup traversal.
    """

    suffix: str = ".xml"
    suffixes: Sequence[str] = ()
    parser: str
    content_type: str = "xml"
    para_tags: List[str]
    table_tags: List[str]
    figure_tags: List[str]

    @classmethod
    def all_tags(cls) -> List[str]:
        return cls.para_tags + cls.table_tags + cls.figure_tags

    @classmethod
    def check_suffix(cls, suffix: str) -> bool:
        candidates = list(cls.suffixes) if cls.suffixes else [cls.suffix]
        lowered = suffix.lower()
        return any(lowered == c.lower() for c in candidates)

    @classmethod
    def supports(cls, path: Path, raw_text: str) -> bool:
        """Return ``True`` if this parser can handle the given file."""
        return cls.check_suffix(path.suffix.lower())

    @classmethod
    @abstractmethod
    def open_file(cls, filepath: str):
        """Load the file and return a parse-ready object (usually BeautifulSoup)."""

    @classmethod
    @abstractmethod
    def parsing(cls, file_bs) -> list:
        """Parse and return a list of Paragraph objects."""

    @classmethod
    @abstractmethod
    def get_metadata(cls, file_bs):
        """Extract and return a Metadata object."""
