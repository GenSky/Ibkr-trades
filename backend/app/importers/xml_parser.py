"""XXE-safe IBKR Flex XML parsing.

Uses defusedxml so external entities / DTD tricks are rejected. Every
element's attributes are preserved verbatim as the raw row.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from defusedxml import ElementTree as SafeET

from .fields import canonical_section

_CONTAINERS = {"FlexQueryResponse", "FlexStatements", "FlexStatement"}


@dataclass
class ParsedFile:
    file_type: str  # activity_flex_xml, trade_confirmation_xml, ...
    # canonical section name -> list of raw rows (dicts). Order preserved.
    sections: dict[str, list[dict]] = field(default_factory=dict)
    statement_meta: dict = field(default_factory=dict)  # FlexStatement attributes
    warnings: list[str] = field(default_factory=list)


def parse_flex_xml(content: bytes) -> ParsedFile:
    try:
        root = SafeET.fromstring(content)
    except Exception as exc:  # includes defusedxml EntitiesForbidden (XXE attempts)
        raise ValueError(f"XML parse failed: {exc}") from exc

    if root.tag != "FlexQueryResponse":
        raise ValueError(f"Not an IBKR Flex XML file (root element {root.tag!r})")

    query_type = (root.get("type") or "").upper()
    parsed = ParsedFile(file_type="activity_flex_xml")

    def walk(elem, parent_tag: str) -> None:
        for child in elem:
            if child.tag in _CONTAINERS:
                if child.tag == "FlexStatement" and child.attrib:
                    parsed.statement_meta = dict(child.attrib)
                walk(child, child.tag)
                continue
            if len(child) > 0:
                # Container section, e.g. <Trades><Trade/></Trades>. Rows that
                # ALSO carry attributes on the container itself are rare; keep them.
                if child.attrib:
                    parsed.sections.setdefault(canonical_section(child.tag), []).append(
                        dict(child.attrib)
                    )
                walk(child, child.tag)
                continue
            if not child.attrib:
                continue
            # Leaf row. Bucket under the enclosing container when there is one,
            # else under the row's own tag (both alias to the same canonical name).
            owner = parent_tag if parent_tag not in _CONTAINERS else child.tag
            section = canonical_section(owner)
            if section == "_meta":
                section = canonical_section(child.tag)
            if section == "_meta":
                continue
            parsed.sections.setdefault(section, []).append(dict(child.attrib))

    walk(root, root.tag)

    has_confirms = "TradeConfirms" in parsed.sections
    if query_type == "TCF" or (has_confirms and "Trades" not in parsed.sections):
        parsed.file_type = "trade_confirmation_xml"
    if query_type not in ("AF", "TCF", ""):
        parsed.warnings.append(
            f"Unrecognized FlexQueryResponse type={query_type!r}; treating as {parsed.file_type}"
        )
    return parsed
