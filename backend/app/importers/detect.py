"""File-type detection and safe filename handling."""

from __future__ import annotations

import hashlib
import re

from .csv_parser import parse_flex_csv
from .xml_parser import ParsedFile, parse_flex_xml


def sanitize_filename(name: str) -> str:
    """Strip path components and dangerous characters from an uploaded name."""
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w.\- ]", "_", name).strip() or "upload"
    return name[:200]


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def parse_any(content: bytes) -> ParsedFile:
    """Detect XML vs CSV by content (not by extension) and parse."""
    head = content.lstrip()[:200]
    if head.startswith(b"<?xml") or head.startswith(b"<FlexQueryResponse"):
        return parse_flex_xml(content)
    if head.startswith(b"<"):
        return parse_flex_xml(content)  # will raise a clear error if not Flex
    return parse_flex_csv(content)
