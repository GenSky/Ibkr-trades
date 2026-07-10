"""Adapter registry: canonical Flex section name -> row adapter."""

from __future__ import annotations

from collections.abc import Callable

from ..canonical import AdaptResult
from .base import AdapterContext, EventContractRules
from .cash import adapt_cash_row
from .corporate import adapt_corporate_action_row, adapt_informational_row, adapt_option_eae_row
from .reported import (
    adapt_change_in_nav_row,
    adapt_equity_summary_row,
    adapt_mtm_performance_row,
)
from .trades import adapt_trade_row

Adapter = Callable[[dict, AdapterContext], AdaptResult]

SECTION_ADAPTERS: dict[str, Adapter] = {
    "Trades": adapt_trade_row,
    "TradeConfirms": adapt_trade_row,
    "Orders": adapt_trade_row,
    "CashTransactions": adapt_cash_row,
    "StatementOfFunds": adapt_informational_row("StatementOfFunds"),
    "CorporateActions": adapt_corporate_action_row,
    "OptionEAE": adapt_option_eae_row,
    "EquitySummary": adapt_equity_summary_row,
    "MTMPerformance": adapt_mtm_performance_row,
    "FIFOPerformance": adapt_informational_row("FIFOPerformance"),
    "ChangeInNAV": adapt_change_in_nav_row,
    "OpenPositions": adapt_informational_row("OpenPositions"),
    "SecuritiesInfo": adapt_informational_row("SecuritiesInfo"),
    "AccountInformation": adapt_informational_row("AccountInformation"),
    "TransactionFees": adapt_cash_row,
    "InterestAccruals": adapt_informational_row("InterestAccruals"),
}

__all__ = ["SECTION_ADAPTERS", "AdapterContext", "EventContractRules", "AdaptResult"]
