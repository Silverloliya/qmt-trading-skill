"""Unit tests for the cross-platform read-only market client."""

from qmt_bridge.public_market import TencentMarketClient


def test_source_symbol_conversion() -> None:
    assert TencentMarketClient._source_symbol("000001.SZ") == "sz000001"
    assert TencentMarketClient._source_symbol("600519.SH") == "sh600519"
    assert TencentMarketClient._source_symbol("not-a-symbol") == ""


def test_quote_parser_uses_expected_tencent_fields() -> None:
    fields = [""] * 36
    fields[1] = "平安银行"
    fields[3] = "11.11"
    fields[4] = "11.25"
    fields[5] = "11.22"
    fields[9] = "11.11"
    fields[19] = "11.12"
    fields[30] = "20260814154715"
    fields[33] = "11.23"
    fields[34] = "11.11"
    fields[35] = "11.11/832344/929098438"

    quote = TencentMarketClient._parse_quote_fields("000001.SZ", fields)

    assert quote["name"] == "平安银行"
    assert quote["lastPrice"] == 11.11
    assert quote["lastClose"] == 11.25
    assert quote["bidPrice"] == [11.11]
    assert quote["askPrice"] == [11.12]
    assert quote["volume"] == 832344
    assert quote["amount"] == 929098438
    assert quote["time"] == "2026-08-14 15:47:15"


def test_kline_parser_returns_market_engine_shape() -> None:
    record = TencentMarketClient._parse_kline_row(
        ["2026-08-14", "11.22", "11.11", "11.23", "11.11", "832344"]
    )

    assert record == {
        "time": "2026-08-14",
        "open": 11.22,
        "close": 11.11,
        "high": 11.23,
        "low": 11.11,
        "volume": 832344,
    }
