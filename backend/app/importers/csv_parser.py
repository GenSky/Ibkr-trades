"""IBKR Flex CSV parsing.

Flex CSV output varies with query options. Supported shapes:

1. Sectioned ("<Section>,Header,..." / "<Section>,Data,..." rows) — the
   Activity-statement style. Section labels may be human names ("Trades") or
   short codes ("TRNT"); both alias to canonical section names.
2. BOF/BOS framed ("BOF"/"BOS"/"EOS"/"EOF" marker lines with section codes),
   with a column-header line at the start of each section.
3. A single flat table with one header row (a Flex query exported as a single
   section) — the section is inferred from the columns present.

Rows are preserved verbatim (original header names as keys).
"""

from __future__ import annotations

import csv
import io

from .fields import canonical_section, norm_key
from .xml_parser import ParsedFile

_MARKERS = {"BOF", "EOF", "BOS", "EOS", "HEADER", "DATA", "FOOTER"}


def _decode(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode CSV file")


def _classify_flat(headers: list[str]) -> str:
    keys = {norm_key(h) for h in headers}
    if keys & {"buysell", "tradeprice", "tradeid", "ibexecid"}:
        return "Trades"
    if keys & {"amount", "type"} and "tradeprice" not in keys:
        return "CashTransactions"
    return "Trades"


def parse_flex_csv(content: bytes) -> ParsedFile:
    text = _decode(content)
    rows = [r for r in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in r)]
    if not rows:
        raise ValueError("Empty CSV file")

    parsed = ParsedFile(file_type="activity_flex_csv")
    sections = parsed.sections

    second_cells = {r[1].strip().upper() for r in rows if len(r) > 1}
    sectioned = bool(second_cells & {"HEADER", "DATA"})
    framed = any(r[0].strip().upper() in {"BOF", "BOS"} for r in rows)

    if sectioned:
        headers_by_section: dict[str, list[str]] = {}
        for r in rows:
            if len(r) < 2:
                continue
            label, kind = r[0].strip(), r[1].strip().upper()
            section = canonical_section(label)
            if kind == "HEADER":
                headers_by_section[section] = [c.strip() for c in r[2:]]
            elif kind == "DATA":
                headers = headers_by_section.get(section)
                if headers is None:
                    parsed.warnings.append(f"Data row before header in section {label!r}; skipped")
                    continue
                values = r[2:]
                row = {h: (values[i] if i < len(values) else "") for i, h in enumerate(headers)}
                sections.setdefault(section, []).append(row)
    elif framed:
        current: str | None = None
        frame_headers: list[str] | None = None
        for r in rows:
            tag = r[0].strip().upper()
            if tag == "BOS":
                current = canonical_section(r[1].strip()) if len(r) > 1 else None
                frame_headers = None
                continue
            if tag in ("EOS", "BOF", "EOF"):
                if tag == "EOS":
                    current = None
                continue
            if current is None:
                continue
            if frame_headers is None:
                frame_headers = [c.strip() for c in r]
                continue
            row = {h: (r[i] if i < len(r) else "") for i, h in enumerate(frame_headers)}
            sections.setdefault(current, []).append(row)
    else:
        flat_headers = [c.strip() for c in rows[0]]
        section = _classify_flat(flat_headers)
        for r in rows[1:]:
            row = {h: (r[i] if i < len(r) else "") for i, h in enumerate(flat_headers)}
            sections.setdefault(section, []).append(row)

    trades_rows = sections.get("Trades", []) + sections.get("TradeConfirms", [])
    keys = {norm_key(k) for row in trades_rows[:5] for k in row}
    # Trade-confirmation exports carry confirm-specific columns and no realized P&L
    if "TradeConfirms" in sections or (
        trades_rows
        and "fifopnlrealized" not in keys
        and {"commission", "brokerexecutioncommission"} & keys
        and "netcash" not in keys
    ):
        parsed.file_type = "trade_confirmation_csv"
    return parsed
