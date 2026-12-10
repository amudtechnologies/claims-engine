"""Corpus-wide charts for the landing's "Estadísticas" section.

The same `insights.Chart` shapes the detail page draws for one party, here
over every deposit in `core/claim`. Aggregation runs in DuckDB against the
local cache (millions of rows never reach Python); only a few hundred
(year, department, amount range) totals come back, and every chart is a full
partition of them — each chart adds up to the landing's "valor total de los
depósitos identificados" (`party_search.total_claim_amount_cop`).

A deposit counts once, in the year of its latest publication — the same
"latest observation" rule the detail page uses to place a deposit in one
period. 2017-1 never yields claims (its rows are case actions, not
deposits; project-context.md §7, Phase 4), so the series starts in 2018.

The aggregation never runs on the request path: it scans every claim and
observation, which on the production instance (t3.micro, 1 GB) blocked the
web workers for over a minute. `sync_core_cache` computes it once per sync
(`write_slices`) into a small JSON next to the Parquet cache; the landing
only reads that file, and shows no statistics section while it is missing.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path

import duckdb

from . import core_cache, insights
from .insights import AMOUNT_RANGES, DANE_DEPARTMENTS, NO_DATA, Bar, Chart, ChartTab

# Keeps the once-per-sync aggregation from starving the web workers on a
# small instance: one thread, a memory cap, spill to disk past it.
_DUCKDB_CONFIG = {"threads": 1, "memory_limit": "256MB", "preserve_insertion_order": False}


@dataclass(frozen=True)
class Slice:
    year: str | None
    department_code: str | None
    amount_range: str
    count: int
    amount_cop: int


def _amount_range_sql() -> tuple[str, list[str]]:
    """`insights.amount_range` as a SQL CASE, labels passed as parameters.
    A deposit with no amount (a handful in the corpus) goes to "Sin dato"."""
    whens = " ".join("WHEN c.amount_cop < ? THEN ?" for _ in AMOUNT_RANGES[:-1])
    whens = f"WHEN c.amount_cop IS NULL THEN ? {whens}"
    params: list = [NO_DATA]
    for label, _, high in AMOUNT_RANGES[:-1]:
        params += [high, label]
    params.append(AMOUNT_RANGES[-1][0])
    return f"CASE {whens} ELSE ? END", params


@dataclass(frozen=True)
class LatestPublication:
    """The corpus-wide latest publication, for the landing's panel (D32):
    the deposits whose latest observation is in it, as the detail page
    places a deposit in one period."""

    period: str
    deposit_count: int
    amount_cop: int
    court_count: int


def stats_path() -> Path:
    return core_cache.cache_dir() / "corpus_stats.json"


def latest_path() -> Path:
    return core_cache.cache_dir() / "latest_publication.json"


def _fetch_slices() -> list[Slice]:
    path = core_cache.table_path
    amount_range, params = _amount_range_sql()
    con = duckdb.connect(config=_DUCKDB_CONFIG)
    con.execute(f"SET temp_directory = '{core_cache.cache_dir() / 'duckdb_tmp'}'")
    rows = con.execute(
        f"""
        WITH latest AS (
            -- Periods are 'YYYY-S' strings, so MAX is the latest one.
            SELECT o.claim_id, MAX(f.period) AS period
            FROM read_parquet('{path("observation")}') o
            JOIN read_parquet('{path("capture")}') USING (capture_id)
            JOIN read_parquet('{path("file")}') f USING (file_id)
            GROUP BY o.claim_id
        )
        SELECT
            LEFT(latest.period, 4) AS year,
            -- Same validation as `insights.department`: a court account's
            -- first two digits are its DANE department code.
            CASE WHEN regexp_full_match(court.court_account, '[0-9]{{5,}}')
                 THEN LEFT(court.court_account, 2) END AS department_code,
            {amount_range} AS amount_range,
            COUNT(*),
            COALESCE(SUM(c.amount_cop), 0)
        FROM read_parquet('{path("claim")}') c
        LEFT JOIN latest USING (claim_id)
        LEFT JOIN read_parquet('{path("court")}') court USING (court_id)
        GROUP BY ALL
        """,
        params,
    ).fetchall()
    return [Slice(*row) for row in rows]


def _fetch_latest() -> LatestPublication | None:
    path = core_cache.table_path
    con = duckdb.connect(config=_DUCKDB_CONFIG)
    con.execute(f"SET temp_directory = '{core_cache.cache_dir() / 'duckdb_tmp'}'")
    row = con.execute(
        f"""
        WITH latest AS (
            SELECT o.claim_id, MAX(f.period) AS period
            FROM read_parquet('{path("observation")}') o
            JOIN read_parquet('{path("capture")}') USING (capture_id)
            JOIN read_parquet('{path("file")}') f USING (file_id)
            GROUP BY o.claim_id
        )
        SELECT latest.period, COUNT(*), COALESCE(SUM(c.amount_cop), 0),
               COUNT(DISTINCT c.court_id)
        FROM read_parquet('{path("claim")}') c
        JOIN latest USING (claim_id)
        WHERE latest.period = (SELECT MAX(period) FROM latest)
        GROUP BY latest.period
        """
    ).fetchone()
    con.close()
    return LatestPublication(*row) if row else None


def _write_json(target: Path, payload) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=target.parent, suffix=".json", delete=False, encoding="utf-8"
    ) as tmp:
        json.dump(payload, tmp, ensure_ascii=False)
    os.replace(tmp.name, target)


def write_slices() -> int:
    """Recomputes the aggregation and replaces `stats_path()` atomically,
    then the latest publication's summary (`latest_path()`). Called by
    `sync_core_cache` after the Parquet tables are in place."""
    rows = _fetch_slices()
    _write_json(stats_path(), [asdict(row) for row in rows])
    latest = _fetch_latest()
    if latest:
        _write_json(latest_path(), asdict(latest))
    return len(rows)


@lru_cache(maxsize=1)
def _read_slices(_mtime: float) -> list[Slice]:
    with stats_path().open(encoding="utf-8") as handle:
        return [Slice(**row) for row in json.load(handle)]


def slices() -> list[Slice] | None:
    """The precomputed totals, re-read only when a sync replaces the file."""
    try:
        mtime = stats_path().stat().st_mtime
    except FileNotFoundError:
        return None
    return _read_slices(mtime)


@lru_cache(maxsize=1)
def _read_latest(_mtime: float) -> LatestPublication:
    with latest_path().open(encoding="utf-8") as handle:
        return LatestPublication(**json.load(handle))


def latest_publication() -> LatestPublication | None:
    """The precomputed latest publication, or None until a sync wrote it."""
    try:
        mtime = latest_path().stat().st_mtime
    except FileNotFoundError:
        return None
    return _read_latest(mtime)


def _totals(rows: list[Slice], key) -> dict[str, tuple[int, int]]:
    totals: dict[str, tuple[int, int]] = {}
    for row in rows:
        label = key(row)
        count, amount = totals.get(label, (0, 0))
        totals[label] = (count + row.count, amount + row.amount_cop)
    return totals


def _by_year_bars(rows: list[Slice]) -> list[Bar]:
    totals = _totals(rows, lambda row: row.year or NO_DATA)
    years = sorted(label for label in totals if label != NO_DATA)
    if NO_DATA in totals:
        years.append(NO_DATA)
    return [Bar(year, *totals[year]) for year in years]


def charts(rows: list[Slice]) -> list[Chart]:
    year_bars = _by_year_bars(rows)
    department_totals = _totals(
        rows, lambda row: DANE_DEPARTMENTS.get(row.department_code or "", NO_DATA)
    )
    range_totals = _totals(rows, lambda row: row.amount_range)
    return [
        Chart(
            slug="year-count",
            dimension="Año",
            title="Evolución histórica por año: cantidad de depósitos",
            measure="count",
            orientation="vertical",
            bars=year_bars,
        ),
        Chart(
            slug="year-amount",
            dimension="Año",
            title="Evolución anual: valor de los depósitos",
            measure="amount",
            orientation="vertical",
            bars=year_bars,
        ),
        Chart(
            slug="department",
            dimension="Departamento",
            title="Distribución geográfica por departamento",
            measure="amount",
            orientation="horizontal",
            bars=insights._ranked(department_totals, top=insights.TOP_DEPARTMENTS),
            summary="Valor y cantidad de depósitos según el departamento del despacho",
        ),
        Chart(
            slug="amount-range",
            dimension="Rango de valor",
            title="Distribución por rangos de valor",
            measure="count",
            orientation="horizontal",
            bars=[Bar(label, *range_totals.get(label, (0, 0))) for label, _, _ in AMOUNT_RANGES]
            + ([Bar(NO_DATA, *range_totals[NO_DATA])] if NO_DATA in range_totals else []),
        ),
    ]


def corpus_charts() -> list[Chart] | None:
    """The landing's four charts, or None until a sync has written them."""
    rows = slices()
    return charts(rows) if rows else None


def _share(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


# How each amount range reads inside a sentence.
_RANGE_PHRASES = {
    "< $1M": "de menos de $\u00a01\u00a0M",
    "$1M–$10M": "de entre $\u00a01\u00a0M y $\u00a010\u00a0M",
    "$10M–$100M": "de entre $\u00a010\u00a0M y $\u00a0100\u00a0M",
    "≥ $100M": "de $\u00a0100\u00a0M o más",
}


def landing_tabs(
    charts: list[Chart], latest_year: str | None, money
) -> tuple[list[ChartTab], list[ChartTab]]:
    """The landing's two cards (D32), from `charts`: «Evolución por año»
    (value, deposits; the latest publication's year highlighted) and
    «Distribución» (department, amount range). Each tab opens with one
    sentence read off its own bars."""
    year_count, year_amount, department, amount_range = charts
    # A figure never wraps away from its "$" inside a sentence.
    plain_money = money

    def money(amount: int) -> str:
        return plain_money(amount).replace(" ", "\u00a0")

    # The handful of deposits published without an amount would be an empty bar.
    amount_range = replace(
        amount_range, bars=[bar for bar in amount_range.bars if bar.label != NO_DATA]
    )

    def highlight(chart: Chart) -> Chart:
        bars = [replace(bar, highlight=bar.label == latest_year) for bar in chart.bars]
        return replace(chart, bars=bars)

    years = [bar for bar in year_count.bars if bar.label != NO_DATA]
    top_value = max(years, key=lambda bar: bar.amount_cop)
    top_count = max(years, key=lambda bar: bar.count)
    count_text = f"{top_count.count:,}".replace(",", ".")
    evolution = [
        ChartTab(
            highlight(year_amount),
            "Valor",
            f"{top_value.label} fue el año de mayor valor identificado: "
            f"{money(top_value.amount_cop)}.",
        ),
        ChartTab(
            highlight(year_count),
            "Depósitos",
            f"{top_count.label} fue el año con más depósitos identificados: {count_text}.",
        ),
    ]
    # The largest amount range that has deposits: its weight in the value.
    big = next(
        (bar for bar in reversed(amount_range.bars) if bar.label != NO_DATA and bar.count), None
    )
    range_text = ""
    if big:
        verb = "suma" if big.count == 1 else "suman"
        phrase = _RANGE_PHRASES.get(big.label, big.label)
        range_text = (
            f"{insights._deposit_word(big.count)} {phrase} {verb} "
            f"{money(big.amount_cop)}, el {_share(big.amount_cop, amount_range.total_amount_cop)}"
            "\u00a0% del valor identificado."
        )
    distribution = [
        ChartTab(
            department,
            "Por departamento",
            insights.department_insight(department, "identificado", money),
        ),
        ChartTab(replace(amount_range, measure="amount"), "Por rango de valor", range_text),
    ]
    return evolution, distribution
