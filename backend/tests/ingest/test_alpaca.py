from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
import pytest

from app.config import Settings
from app.ingest.alpaca import NEW_YORK, AlpacaClient, AlpacaError

SECRET = "super-secret-key-value"
SETTINGS = Settings(alpaca_api_key_id="key-id", alpaca_api_secret_key=SECRET,
                    alpaca_data_url="https://data.test", alpaca_trading_url="https://trade.test")
START = datetime(2024, 1, 1, tzinfo=timezone.utc)
END = datetime(2024, 1, 31, tzinfo=timezone.utc)


def client_for(handler) -> AlpacaClient:
    return AlpacaClient(SETTINGS, httpx.Client(transport=httpx.MockTransport(handler)))


def test_refuses_to_start_without_keys():
    with pytest.raises(AlpacaError, match="alpaca_not_configured"):
        AlpacaClient(Settings(alpaca_api_key_id="", alpaca_api_secret_key=""))


def test_keys_travel_in_headers_only():
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        return httpx.Response(200, json=[])

    client_for(handler).assets()
    assert seen[0].headers["APCA-API-KEY-ID"] == "key-id"
    assert seen[0].headers["APCA-API-SECRET-KEY"] == SECRET
    assert SECRET not in str(seen[0].url)


def test_errors_never_contain_the_secret():
    def handler(request):
        return httpx.Response(403, text=f"forbidden for {SECRET}")

    with pytest.raises(AlpacaError) as info:
        client_for(handler).assets()
    assert SECRET not in str(info.value)
    assert "http_403" in str(info.value)


def test_assets_mapped():
    def handler(request):
        assert request.url.path == "/v2/assets"
        return httpx.Response(200, json=[
            {"symbol": "AAPL", "name": "Apple Inc. Common Stock", "exchange": "NASDAQ", "status": "active",
             "tradable": True},
            {"symbol": "XYZ", "name": "", "exchange": "NYSE", "status": "active", "tradable": False},
        ])

    rows = client_for(handler).assets()
    assert [(r.symbol, r.name, r.exchange, r.active) for r in rows] == [
        ("AAPL", "Apple Inc. Common Stock", "NASDAQ", True), ("XYZ", "XYZ", "NYSE", False)]


def test_bars_follow_pages_and_ask_for_raw_prices():
    calls = []

    def handler(request: httpx.Request):
        calls.append(dict(request.url.params))
        if "page_token" not in request.url.params:
            return httpx.Response(200, json={"bars": {"AAPL": [
                {"t": "2024-01-02T14:00:00Z", "o": 185.1, "h": 186, "l": 184.5, "c": 185.9, "v": 1000}]},
                "next_page_token": "p2"})
        return httpx.Response(200, json={"bars": {"AAPL": [
            {"t": "2024-01-02T15:00:00Z", "o": 185.9, "h": 187, "l": 185.5, "c": 186.5, "v": 2000}]},
            "next_page_token": None})

    bars = list(client_for(handler).bars(["AAPL"], "1h", START, END))
    assert len(bars) == 2 and len(calls) == 2
    assert calls[0]["adjustment"] == "raw" and calls[0]["timeframe"] == "1Hour"
    assert calls[1]["page_token"] == "p2"
    assert bars[0].start == datetime(2024, 1, 2, 14, tzinfo=timezone.utc)
    assert bars[0].end == datetime(2024, 1, 2, 15, tzinfo=timezone.utc)
    assert bars[0].open == Decimal("185.1")


def test_daily_bar_visible_only_after_extended_hours():
    def handler(request):
        return httpx.Response(200, json={"bars": {"AAPL": [
            {"t": "2024-07-01T04:00:00Z", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]}})

    bar = next(client_for(handler).bars(["AAPL"], "1d", START, END))
    assert bar.start == datetime(2024, 7, 1, 9, 30, tzinfo=NEW_YORK)
    assert bar.end == datetime(2024, 7, 1, 20, 0, tzinfo=NEW_YORK)


def test_news_uses_first_publication_time():
    def handler(request):
        assert request.url.path == "/v1beta1/news"
        return httpx.Response(200, json={"news": [{
            "id": 42, "headline": " Apple beats ", "summary": "s", "url": "https://x", "source": "benzinga",
            "created_at": "2024-01-03T12:00:00Z", "updated_at": "2024-01-09T12:00:00Z", "symbols": ["AAPL"]}]})

    item = next(client_for(handler).news(["AAPL"], START, END))
    assert item.external_id == "42" and item.headline == "Apple beats"
    assert item.published_at == datetime(2024, 1, 3, 12, tzinfo=timezone.utc)


def test_corporate_actions_mapped_to_market_open():
    def handler(request):
        return httpx.Response(200, json={"corporate_actions": {
            "forward_splits": [{"symbol": "NVDA", "old_rate": 1, "new_rate": 10, "ex_date": "2024-06-10"}],
            "reverse_splits": [{"symbol": "ABC", "old_rate": 10, "new_rate": 1, "ex_date": "2024-03-01"}],
            "cash_dividends": [{"symbol": "AAPL", "rate": 0.24, "ex_date": "2024-02-09"},
                               {"symbol": "ZERO", "rate": 0, "ex_date": "2024-02-09"}],
        }})

    rows = list(client_for(handler).corporate_actions(["NVDA", "ABC", "AAPL"], date(2024, 1, 1), date(2024, 12, 31)))
    by_symbol = {r.symbol: r for r in rows}
    assert set(by_symbol) == {"NVDA", "ABC", "AAPL"}
    assert by_symbol["NVDA"].ratio == Decimal(10) and by_symbol["ABC"].ratio == Decimal("0.1")
    assert by_symbol["AAPL"].amount == Decimal("0.24")
    assert by_symbol["NVDA"].effective_at == datetime(2024, 6, 10, 9, 30, tzinfo=NEW_YORK)
