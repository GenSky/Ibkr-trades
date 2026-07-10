import datetime as dt

from app.timeutil import pacific_date, parse_date, parse_datetime, to_pacific, to_utc


def test_parse_formats():
    for raw in ("20260315;093015", "20260315 093015", "2026-03-15 09:30:15", "2026-03-15;09:30:15"):
        parsed = parse_datetime(raw)
        assert parsed is not None
        assert (parsed.year, parsed.month, parsed.day, parsed.hour) == (2026, 3, 15, 9)


def test_parse_iso_with_offset():
    parsed = parse_datetime("2026-03-15T09:30:15-04:00")
    assert parsed is not None
    assert to_utc(parsed).hour == 13


def test_parse_tz_abbreviation():
    parsed = parse_datetime("20260315;093015 EST")
    assert parsed is not None
    assert parsed.tzinfo is not None


def test_date_only_is_midday_dst_safe():
    parsed = parse_datetime("20260315")
    assert parsed is not None and parsed.hour == 12
    assert pacific_date(parsed) == dt.date(2026, 3, 15)


def test_utc_to_pacific_never_truncates():
    # 22:00 Eastern on Mar 3 = 03:00 UTC Mar 4 = 19:00 Pacific Mar 3.
    parsed = parse_datetime("20260303;220000", "America/New_York")
    assert to_utc(parsed).date() == dt.date(2026, 3, 4)
    assert pacific_date(parsed) == dt.date(2026, 3, 3)
    assert to_pacific(parsed).hour == 19


def test_sunday_evening_trade_stays_on_sunday_pacific():
    parsed = parse_datetime("20260308;213000", "America/New_York")  # Sunday 21:30 ET (EDT)
    assert pacific_date(parsed) == dt.date(2026, 3, 8)
    assert to_pacific(parsed).hour == 18


def test_parse_date_variants():
    assert parse_date("20260302") == dt.date(2026, 3, 2)
    assert parse_date("2026-03-02") == dt.date(2026, 3, 2)
    assert parse_date("") is None
