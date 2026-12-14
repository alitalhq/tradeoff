"""A fictional market for demos and the course report: no API keys, same data on every run.

Six made-up companies on a made-up exchange (DEMO), two years of hourly and daily bars, news that
moves the price when it is published, one 2-for-1 split and quarterly dividends. Prices are raw
(not split-adjusted), like Alpaca's: the replay applies the split from corporate_action.
"""

import math
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import psycopg

from app.ingest.alpaca import ActionRow, BarRow, NewsRow
from app.ingest.store import Counts, exchange_id, sector_id, store_bars, store_corporate_actions, store_news

NY = ZoneInfo("America/New_York")
SOURCE = "demo"
EXCHANGE = ("DEMO", "Tradeoff Demo Borsası")
FIRST_DAY, LAST_DAY = date(2024, 1, 2), date(2025, 12, 31)
OPEN, CLOSE = time(9, 30), time(16, 0)
CENT = Decimal("0.01")


@dataclass(frozen=True)
class DemoCompany:
    symbol: str
    name: str
    sector: str
    price: float
    drift: float  # yearly
    vol: float  # yearly
    seed: int


COMPANIES = (
    DemoCompany("ALFA", "Alfa Teknoloji", "Teknoloji", 98.0, 0.18, 0.32, 11),
    DemoCompany("BETA", "Beta Yazılım", "Yazılım", 49.0, 0.10, 0.38, 23),
    DemoCompany("GAMA", "Gama Enerji", "Enerji", 72.0, 0.04, 0.27, 37),
    DemoCompany("DLTA", "Delta Sağlık", "Sağlık", 135.0, 0.07, 0.22, 41),
    DemoCompany("EPSN", "Epsilon Finans", "Finans", 31.0, 0.05, 0.20, 53),
    DemoCompany("ZETA", "Zeta Perakende", "Perakende", 22.0, -0.06, 0.35, 67),
)

SPLIT = ("ALFA", date(2025, 6, 2), Decimal(2))
DIVIDEND = ("EPSN", Decimal("0.45"))
DIVIDEND_MONTHS = (3, 6, 9, 12)

GOOD = (
    ("{name} yeni ürününü duyurdu", "Şirket, yeni ürün ailesinin önümüzdeki çeyrekte satışa çıkacağını açıkladı."),
    ("{name} çeyrek sonuçlarını açıkladı: gelir beklentileri aştı", "Gelir yıllık bazda belirgin şekilde arttı."),
    ("{name} büyük bir kamu ihalesini kazandı", "Sözleşmenin üç yıla yayılacağı belirtildi."),
    ("Analistler {name} için hedef fiyatı yükseltti", "Aracı kurum, büyüme beklentisini yukarı yönlü güncelledi."),
    ("{name} yurt dışında yeni bir pazara giriyor", "Şirket, ilk satışların yıl sonunda başlamasını bekliyor."),
)
BAD = (
    ("{name} çeyrek sonuçlarında beklentilerin gerisinde kaldı", "Kâr marjı bir önceki çeyreğe göre daraldı."),
    ("{name} teslimatları erteledi", "Üretim hattındaki arıza nedeniyle teslimatların gecikeceği açıklandı."),
    ("Analistler {name} için tavsiyesini düşürdü", "Aracı kurum, değerlemenin pahalı olduğunu belirtti."),
    ("{name} hakkında rekabet soruşturması başlatıldı", "Kurul, şirketin fiyatlama politikasını inceleyecek."),
    ("{name} üst yönetiminde beklenmedik istifa", "Şirket, yeni yöneticinin kısa sürede atanacağını açıkladı."),
)
NEUTRAL = (
    ("{name} genel kurul tarihini açıkladı", "Toplantının gündeminde olağan maddeler yer alıyor."),
    ("{name} yeni yatırımcı ilişkileri direktörünü atadı", "Atama ay sonunda yürürlüğe girecek."),
)
SECTOR_NEWS = (
    ("Teknoloji sektöründe hareketlilik", "Yazılım ve donanım şirketlerine yatırımcı ilgisi arttı.", ("ALFA", "BETA"), 0.015),
)


def _trading_days() -> list[date]:
    days, day = [], FIRST_DAY
    while day <= LAST_DAY:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def _hour_starts(day: date) -> list[tuple[datetime, datetime]]:
    start = datetime.combine(day, OPEN, NY)
    close = datetime.combine(day, CLOSE, NY)
    slots = []
    while start < close:
        slots.append((start, min(start + timedelta(hours=1), close)))
        start += timedelta(hours=1)
    return slots


def _money(value: float) -> Decimal:
    return Decimal(str(max(value, 0.01))).quantize(CENT)


def build_demo() -> tuple[list[BarRow], list[NewsRow], list[ActionRow]]:
    days = _trading_days()
    bars: list[BarRow] = []
    news: list[NewsRow] = []
    actions: list[ActionRow] = []
    shocks: dict[tuple[str, datetime], float] = {}

    for c in COMPANIES:
        rng = random.Random(c.seed)
        for i, day in enumerate(days):
            if rng.random() < 0.09:
                kind = rng.random()
                pool, shock = (GOOD, rng.uniform(0.02, 0.07)) if kind < 0.45 else \
                    (BAD, -rng.uniform(0.02, 0.08)) if kind < 0.85 else (NEUTRAL, 0.0)
                headline, summary = rng.choice(pool)
                at = datetime.combine(day, time(rng.randint(10, 14), rng.choice((0, 15, 30, 45))), NY)
                news.append(NewsRow(SOURCE, f"{c.symbol}-{i}", headline.format(name=c.name), summary,
                                    f"https://example.com/demo/{c.symbol.lower()}/{i}", at, (c.symbol,)))
                shocks[(c.symbol, at)] = shock

    rng = random.Random(7)
    for i, day in enumerate(days):
        for headline, summary, symbols, shock in SECTOR_NEWS:
            if i % 61 == 30:
                at = datetime.combine(day, time(11, 0), NY)
                news.append(NewsRow(SOURCE, f"sector-{i}", headline, summary,
                                    f"https://example.com/demo/sector/{i}", at, symbols))
                for symbol in symbols:
                    shocks[(symbol, at)] = shock * (1 if rng.random() < 0.7 else -1)

    split_symbol, split_day, split_ratio = SPLIT
    split_at = datetime.combine(split_day, OPEN, NY)
    actions.append(ActionRow(split_symbol, "split", split_at, split_ratio, None))
    div_symbol, div_amount = DIVIDEND
    dividend_days = set()
    for year in (2024, 2025):
        for month in DIVIDEND_MONTHS:
            first = next(d for d in days if d.year == year and d.month == month)
            dividend_days.add(first)
            actions.append(ActionRow(div_symbol, "dividend", datetime.combine(first, OPEN, NY), None, div_amount))

    for c in COMPANIES:
        rng = random.Random(c.seed * 1000)
        hourly_drift = c.drift / (252 * 7)
        hourly_vol = c.vol / math.sqrt(252 * 7)
        price = c.price
        company_shocks = sorted((at, s) for (sym, at), s in shocks.items() if sym == c.symbol)
        for day in days:
            if c.symbol == split_symbol and day == split_day:
                price /= float(split_ratio)
            if c.symbol == div_symbol and day in dividend_days:
                price -= float(div_amount)
            day_bars = []
            for start, end in _hour_starts(day):
                open_ = price
                move = rng.gauss(hourly_drift, hourly_vol)
                for at, shock in company_shocks:
                    if start <= at < end:
                        move += shock
                close = max(open_ * math.exp(move), 0.5)
                spread = abs(rng.gauss(0, hourly_vol / 2))
                high = max(open_, close) * (1 + spread)
                low = min(open_, close) * (1 - spread)
                volume = int(rng.uniform(40_000, 160_000) * (1 + abs(move) * 25))
                if c.symbol == split_symbol and day >= split_day:
                    volume *= int(split_ratio)
                day_bars.append(BarRow(c.symbol, "1h", start, end, _money(open_), _money(high), _money(low),
                                       _money(close), volume))
                price = close
            bars.extend(day_bars)
            # The day's bar covers the regular session and is visible from the close.
            bars.append(BarRow(c.symbol, "1d", day_bars[0].start, day_bars[-1].end,
                               day_bars[0].open, max(b.high for b in day_bars), min(b.low for b in day_bars),
                               day_bars[-1].close, sum(b.volume for b in day_bars)))
    return bars, news, actions


def seed_demo(conn: psycopg.Connection, counts: Counts) -> None:
    exchange = exchange_id(conn, *EXCHANGE)
    for c in COMPANIES:
        row = conn.execute(
            "INSERT INTO asset (symbol, name, sector_id, exchange_id) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (symbol) DO NOTHING RETURNING id",
            (c.symbol, c.name, sector_id(conn, c.sector), exchange),
        ).fetchone()
        if row is None:
            counts.skip("asset_exists")
        else:
            counts.inserted += 1
    bars, news, actions = build_demo()
    store_bars(conn, bars, counts)
    store_news(conn, news, counts)
    store_corporate_actions(conn, actions, counts)
