"""Adapter base types and event-contract classification rules."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class EventContractRules:
    """Configurable identification of forecast/event contracts.

    A row is an event contract when ANY of these match. Extend via
    instance fields (kept data-driven so new venues don't require code).
    """

    exchanges: set[str] = field(
        default_factory=lambda: {"FORECASTX", "FCASTX", "FORECASTEX", "KALSHI", "EVENTX"}
    )
    asset_categories: set[str] = field(
        default_factory=lambda: {"EVENT", "EVT", "EVTCON", "FORECAST"}
    )
    symbol_prefixes: tuple[str, ...] = ("FX.", "KX", "FCX.")
    description_patterns: tuple[str, ...] = (
        r"\bFORECAST\b",
        r"\bKALSHI\b",
        r"\bEVENT CONTRACT\b",
        r"\bHIGH TEMP",
        r"\bLOW TEMP",
        r"\bWILL .* (BE|EXCEED|REACH)\b",
    )

    def venue_for(
        self, exchange: str | None, symbol: str | None, description: str | None
    ) -> str | None:
        ex = (exchange or "").upper()
        if ex in ("FORECASTX", "FCASTX", "FORECASTEX"):
            return "FORECASTX"
        if ex == "KALSHI":
            return "KALSHI"
        sym = (symbol or "").upper()
        if sym.startswith(("FX.", "FCX.")):
            return "FORECASTX"
        if sym.startswith("KX"):
            return "KALSHI"
        if self.matches(exchange, None, symbol, description):
            return "EVENT"
        return None

    def matches(
        self,
        exchange: str | None,
        asset_category: str | None,
        symbol: str | None,
        description: str | None,
    ) -> bool:
        if exchange and exchange.upper() in self.exchanges:
            return True
        if asset_category and asset_category.upper() in self.asset_categories:
            return True
        if symbol and symbol.upper().startswith(tuple(p.upper() for p in self.symbol_prefixes)):
            return True
        if description:
            d = description.upper()
            for pat in self.description_patterns:
                if re.search(pat, d):
                    return True
        return False


@dataclass
class AdapterContext:
    """Shared state passed to adapters for one file import."""

    file_type: str
    statement_meta: dict = field(default_factory=dict)
    event_rules: EventContractRules = field(default_factory=EventContractRules)

    def default_account(self) -> str | None:
        return self.statement_meta.get("accountId")
