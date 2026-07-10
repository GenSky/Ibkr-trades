"""Schema-adapter field aliasing.

IBKR emits different field names across Activity Flex, Trade Confirmation
Flex, XML attributes and CSV column headers ("tradePrice" vs "Price" vs
"TradePrice", "buySell" vs "Buy/Sell", ...). Keys are normalized (lowercase,
alphanumeric only) and mapped to canonical names. Fields that don't map are
reported as unknown in import diagnostics — never silently dropped (the raw
row always keeps them).
"""

from __future__ import annotations

import re


def norm_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


# normalized-source-key -> canonical name
FIELD_ALIASES: dict[str, str] = {
    # account
    "accountid": "account",
    "clientaccountid": "account",
    "acctid": "account",
    "account": "account",
    # instrument
    "symbol": "symbol",
    "conid": "conid",
    "contractid": "conid",
    "securityid": "security_id",
    "isin": "security_id",
    "cusip": "security_id",
    "securityidtype": "security_id_type",
    "description": "description",
    "assetcategory": "asset_category",
    "assetclass": "asset_category",
    "subcategory": "sub_category",
    "listingexchange": "listing_exchange",
    "exchange": "exchange",
    "currency": "currency",
    "currencyprimary": "currency",
    "ibcommissioncurrency": "commission_currency",
    "multiplier": "multiplier",
    "strike": "strike",
    "expiry": "expiry",
    "expirationdate": "expiry",
    "lasttradingday": "expiry",
    "putcall": "put_call",
    "putorcall": "put_call",
    "right": "put_call",
    "underlyingsymbol": "underlying",
    "underlyingconid": "underlying_conid",
    "issuer": "issuer",
    "principaladjustfactor": "principal_adjust_factor",
    # identifiers
    "tradeid": "trade_id",
    "transactionid": "transaction_id",
    "execid": "exec_id",
    "ibexecid": "exec_id",
    "executionid": "exec_id",
    "orderid": "order_id",
    "iborderid": "order_id",
    "orderreference": "order_reference",
    "orderref": "order_reference",
    "brokerageorderid": "brokerage_order_id",
    "extexecid": "ext_exec_id",
    # timestamps
    "datetime": "ts",
    "tradedatetime": "ts",
    "ordertime": "order_time",
    "tradedate": "trade_date",
    "reportdate": "report_date",
    "settledate": "settle_date",
    "settledatetarget": "settle_date",
    "orderplacementtime": "order_placement_time",
    "holdingperioddatetime": "holding_period_ts",
    "whenrealized": "when_realized",
    "whenreopened": "when_reopened",
    # economics
    "buysell": "side",
    "side": "side",
    "quantity": "quantity",
    "qty": "quantity",
    "shares": "quantity",
    "tradeprice": "price",
    "price": "price",
    "trademoney": "trade_money",
    "proceeds": "proceeds",
    "grossamount": "proceeds",
    "amount": "amount",
    "netamount": "amount",
    "grossrate": "gross_rate",
    "ibcommission": "commission",
    "commission": "commission",
    "totalcommission": "commission",
    "brokerexecutioncommission": "broker_execution_commission",
    "brokerclearingcommission": "broker_clearing_commission",
    "thirdpartyexecutioncommission": "third_party_execution_commission",
    "thirdpartyclearingcommission": "third_party_clearing_commission",
    "thirdpartyregulatorycommission": "third_party_regulatory_commission",
    "othercommission": "other_commission",
    "fee": "other_fees",
    "fees": "other_fees",
    "otherfees": "other_fees",
    "transactionfees": "other_fees",
    "taxes": "taxes",
    "tax": "taxes",
    "salestax": "taxes",
    "netcash": "net_cash",
    "closeprice": "close_price",
    "mtmpnl": "mtm_pnl",
    "fifopnlrealized": "ibkr_realized_pnl",
    "realizedpnl": "ibkr_realized_pnl",
    "fifopnl": "ibkr_realized_pnl",
    "capitalgainspnl": "capital_gains_pnl",
    "fxpnl": "fx_pnl",
    "costbasis": "cost_basis",
    "cost": "cost_basis",
    "accruedinterest": "accrued_interest",
    # flags
    "opencloseindicator": "open_close",
    "openclose": "open_close",
    "notes": "notes",
    "code": "notes",
    "codes": "notes",
    "transactiontype": "transaction_type",
    "exchorderid": "exch_order_id",
    "levelofdetail": "level_of_detail",
    "changeinquantity": "change_in_quantity",
    "changeinprice": "change_in_price",
    "traderid": "trader_id",
    "isapiorder": "is_api_order",
    "type": "type",
    "activitydescription": "description",
    "activitycode": "activity_code",
    "tradequantity": "quantity",
    "tradegross": "proceeds",
    # cash transactions
    "clientreference": "client_reference",
    # reported summaries
    "total": "mtm_total",
    "totalmtm": "mtm_total",
    "mtm": "mtm_total",
    "stock": "mtm_stock",
    "options": "mtm_options",
    "other": "mtm_other",
    "commissions": "mtm_commissions",
    "transactionfee": "other_fees",
    "startingvalue": "nav_start",
    "endingvalue": "nav_end",
    "realized": "realized",
    "unrealized": "unrealized",
    "realizedpnlbase": "realized",
    "unrealizedpnlbase": "unrealized",
    "reportdatefield": "report_date",
    "fromdate": "from_date",
    "todate": "to_date",
    "date": "report_date",
    "cash": "mtm_cash",
    "dividends": "mtm_dividends",
    "interest": "mtm_interest",
    # option exercise/assign/expire section
    "tradetype": "trade_type",
    "markprice": "mark_price",
    "acctalias": "account_alias",
    "model": "model",
    "serialnumber": "serial_number",
    "deliverytype": "delivery_type",
    "commodity": "commodity",
    "weight": "weight",
    "figi": "figi",
    "relatedtradeid": "related_trade_id",
    "origtradeprice": "orig_trade_price",
    "origtradedate": "orig_trade_date",
    "origtradeid": "orig_trade_id",
    "origorderid": "orig_order_id",
    "cleartraded": "clearing_firm",
    "clearingfirmid": "clearing_firm",
    "rtn": "rtn",
    "initialinvestment": "initial_investment",
    "relatedtransactionid": "related_transaction_id",
    "actionid": "action_id",
    "actiondescription": "description",
    "subtype": "sub_type",
    "sectype": "sec_type",
}


def map_row(raw: dict) -> tuple[dict, list[str]]:
    """Map a raw row's fields to canonical names.

    Returns (canonical_dict, unknown_field_names). Original values are kept
    verbatim; later canonical duplicates never overwrite an earlier non-empty
    value (e.g. CSV 'Date' and 'ReportDate' both mapping to report_date).
    """
    out: dict = {}
    unknown: list[str] = []
    for key, value in raw.items():
        canon = FIELD_ALIASES.get(norm_key(key))
        if canon is None:
            unknown.append(key)
            continue
        if canon in out and (out[canon] not in (None, "")):
            continue
        out[canon] = value
    return out, unknown


# ---- Flex section naming ----------------------------------------------------

# Canonical section names -> aliases seen in XML element names / CSV section
# labels / CSV section codes.
SECTION_ALIASES: dict[str, str] = {
    "trades": "Trades",
    "trade": "Trades",
    "trnt": "Trades",
    "tradeconfirms": "TradeConfirms",
    "tradeconfirm": "TradeConfirms",
    "conf": "TradeConfirms",
    "orders": "Orders",
    "order": "Orders",
    "cashtransactions": "CashTransactions",
    "cashtransaction": "CashTransactions",
    "ctrn": "CashTransactions",
    "optioneae": "OptionEAE",
    "optioneaes": "OptionEAE",
    "oeae": "OptionEAE",
    "corporateactions": "CorporateActions",
    "corporateaction": "CorporateActions",
    "cact": "CorporateActions",
    "openpositions": "OpenPositions",
    "openposition": "OpenPositions",
    "post": "OpenPositions",
    "equitysummaryinbase": "EquitySummary",
    "equitysummarybyreportdateinbase": "EquitySummary",
    "equitysummary": "EquitySummary",
    "changeinnav": "ChangeInNAV",
    "cnav": "ChangeInNAV",
    "mtmperformancesummaryinbase": "MTMPerformance",
    "mtmperformancesummaryunderlying": "MTMPerformance",
    "mtmperformance": "MTMPerformance",
    "fifoperformancesummaryinbase": "FIFOPerformance",
    "fifoperformancesummaryunderlying": "FIFOPerformance",
    "transactionfees": "TransactionFees",
    "transactionfee": "TransactionFees",
    "interestaccruals": "InterestAccruals",
    "statementoffundsline": "StatementOfFunds",
    "statementoffunds": "StatementOfFunds",
    "stfu": "StatementOfFunds",
    "accountinformation": "AccountInformation",
    "acct": "AccountInformation",
    "flexstatement": "_meta",
    "flexstatements": "_meta",
    "flexqueryresponse": "_meta",
    "securitiesinfo": "SecuritiesInfo",
    "securityinfo": "SecuritiesInfo",
    "secinfo": "SecuritiesInfo",
}


def canonical_section(name: str) -> str:
    return SECTION_ALIASES.get(norm_key(name), name)
