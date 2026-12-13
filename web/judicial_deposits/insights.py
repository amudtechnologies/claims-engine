"""Aggregate charts for the detail page's "Publicaciones anteriores" block
(and the compact ones of the latest publication's block).

Every aggregation happens here, server-side, over one party's deposits; the
template and the browser only ever receive the per-group totals in `Chart`
— never individual deposits, and never a court office's name (only the
deposit preview's one readable row names a court — see preview.py, D29).
Each chart is a full partition of the deposits it was given: every deposit
lands in exactly one bar, so each chart's counts and amounts add up to the
block's totals. A deposit missing the field a chart groups by goes to
"Sin dato", never dropped.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from django.conf import settings

from .party_search import Deposit

NO_DATA = "Sin dato"
OTHERS = "Otros"

# Below this many historical deposits the chart section isn't shown at all.
# Override with `JD_CHARTS_MIN_FINDINGS` in settings.
DEFAULT_MIN_FINDINGS = 10

TOP_DEPARTMENTS = 10

# (label, lower bound inclusive, upper bound exclusive), in COP.
AMOUNT_RANGES = [
    ("< $1M", 0, 1_000_000),
    ("$1M–$10M", 1_000_000, 10_000_000),
    ("$10M–$100M", 10_000_000, 100_000_000),
    ("≥ $100M", 100_000_000, None),
]

# DANE department codes — the first two digits of a court's `court_account`
# (its first five are the municipality's DANE code). Preferred over
# `core/court.department`, a free-text column with dozens of spellings and
# city names mixed in ("VALLE", "Valle Del Cauca", "CALI", "Nari¥o", ...).
DANE_DEPARTMENTS = {
    "05": "Antioquia",
    "08": "Atlántico",
    "11": "Bogotá D.C.",
    "13": "Bolívar",
    "15": "Boyacá",
    "17": "Caldas",
    "18": "Caquetá",
    "19": "Cauca",
    "20": "Cesar",
    "23": "Córdoba",
    "25": "Cundinamarca",
    "27": "Chocó",
    "41": "Huila",
    "44": "La Guajira",
    "47": "Magdalena",
    "50": "Meta",
    "52": "Nariño",
    "54": "Norte de Santander",
    "63": "Quindío",
    "66": "Risaralda",
    "68": "Santander",
    "70": "Sucre",
    "73": "Tolima",
    "76": "Valle del Cauca",
    "81": "Arauca",
    "85": "Casanare",
    "86": "Putumayo",
    "88": "San Andrés y Providencia",
    "91": "Amazonas",
    "94": "Guainía",
    "95": "Guaviare",
    "97": "Vaupés",
    "99": "Vichada",
}


@dataclass(frozen=True)
class Bar:
    label: str
    count: int
    amount_cop: int
    highlight: bool = False


@dataclass(frozen=True)
class Chart:
    slug: str
    title: str
    # Header of the label column in the chart's data table.
    dimension: str
    # What the bar length encodes: "count" or "amount".
    measure: str
    orientation: str  # "vertical" | "horizontal"
    bars: list[Bar]
    summary: str = ""
    # False when summing the bars means nothing — the comparison chart's two
    # bars are separate publications, set side by side to be compared.
    has_total: bool = True
    # A natural person's page: every amount the figure prints keeps only its
    # first two digits (D29), totals included.
    amounts_masked: bool = False

    @property
    def highlighted(self) -> str | None:
        """The label of the highlighted bar (a publication period), if any."""
        return next((bar.label for bar in self.bars if bar.highlight), None)

    @property
    def total_count(self) -> int:
        return sum(bar.count for bar in self.bars)

    @property
    def total_amount_cop(self) -> int:
        return sum(bar.amount_cop for bar in self.bars)


def min_findings() -> int:
    return getattr(settings, "JD_CHARTS_MIN_FINDINGS", DEFAULT_MIN_FINDINGS)


def department(court_account: str | None) -> str:
    if not court_account or not court_account.isdigit() or len(court_account) < 5:
        return NO_DATA
    return DANE_DEPARTMENTS.get(court_account[:2], NO_DATA)


def amount_range(amount_cop: int) -> str:
    for label, low, high in AMOUNT_RANGES:
        if amount_cop >= low and (high is None or amount_cop < high):
            return label
    # Negative amounts never come out of the pipeline; still never drop one.
    return AMOUNT_RANGES[0][0]


def _totals(deposits: Iterable[Deposit], key) -> dict[str, tuple[int, int]]:
    totals: dict[str, tuple[int, int]] = {}
    for deposit in deposits:
        label = key(deposit)
        count, amount = totals.get(label, (0, 0))
        totals[label] = (count + 1, amount + deposit.amount_cop)
    return totals


def by_period(deposits: list[Deposit], periods: list[str], current_period: str | None) -> Chart:
    """One column per publication, oldest first, including the ones the
    party doesn't appear in (count 0) so recurrence is visible."""
    totals = _totals(deposits, lambda d: d.period or NO_DATA)
    labels = list(periods)
    # Periods only the party's deposits carry (or none at all) still count.
    labels += sorted(label for label in totals if label not in periods and label != NO_DATA)
    if NO_DATA in totals:
        labels.append(NO_DATA)
    bars = [
        Bar(label, *totals.get(label, (0, 0)), highlight=label == current_period)
        for label in labels
    ]
    appearances = sum(1 for bar in bars if bar.count and bar.label != NO_DATA)
    publications = sum(1 for bar in bars if bar.label != NO_DATA)
    return Chart(
        slug="period",
        dimension="Publicación",
        title="Evolución por publicación",
        measure="count",
        orientation="vertical",
        bars=bars,
        summary=f"Aparece en {appearances} de {publications} publicaciones",
    )


def by_amount_range(deposits: list[Deposit]) -> Chart:
    totals = _totals(deposits, lambda d: amount_range(d.amount_cop))
    return Chart(
        slug="amount-range",
        dimension="Rango de valor",
        title="Distribución por rango de valor",
        measure="count",
        orientation="horizontal",
        bars=[Bar(label, *totals.get(label, (0, 0))) for label, _, _ in AMOUNT_RANGES],
    )


def _ranked(totals: dict[str, tuple[int, int]], top: int) -> list[Bar]:
    """Bars by amount, largest first; past `top`, the rest fold into
    "Otros". "Sin dato" is never ranked or folded — it always closes the
    list, so missing data stays visible on its own."""
    no_data = totals.pop(NO_DATA, None)
    ranked = sorted(totals.items(), key=lambda item: (-item[1][1], -item[1][0], item[0]))
    bars = [Bar(label, count, amount) for label, (count, amount) in ranked]
    if len(bars) > top:
        rest = bars[top:]
        bars = bars[:top] + [
            Bar(OTHERS, sum(bar.count for bar in rest), sum(bar.amount_cop for bar in rest))
        ]
    if no_data:
        bars.append(Bar(NO_DATA, *no_data))
    return bars


def by_department(deposits: list[Deposit]) -> Chart:
    totals = _totals(deposits, lambda d: department(d.court_account))
    return Chart(
        slug="department",
        dimension="Departamento",
        title="Por departamento",
        measure="amount",
        orientation="horizontal",
        bars=_ranked(totals, top=TOP_DEPARTMENTS),
    )


def _change(current: int, previous: int) -> str:
    """Signed percent change in es-CO ("+12,3 %", "−45,7 %"), with a
    no-break space before "%" so a narrow screen never wraps the sign
    away from its number."""
    change = (current - previous) / previous * 100
    sign = "+" if change >= 0 else "−"
    return f"{sign}{abs(change):.1f}".replace(".", ",") + "\u00a0%"


def by_previous_period(
    deposits: list[Deposit], periods: list[str], current_period: str
) -> Chart | None:
    """The latest publication next to the one right before it in the corpus
    (not the party's own previous appearance), sliced from `by_period`. Bars
    measure value; counts ride the labels and the summary, never a second
    axis. None when there is no earlier publication."""
    if current_period not in periods or periods.index(current_period) == 0:
        return None
    previous_period = periods[periods.index(current_period) - 1]
    by_label = {
        bar.label: bar
        for bar in by_period(deposits, [previous_period, current_period], current_period).bars
    }
    previous, current = by_label[previous_period], by_label[current_period]
    if previous.count:
        summary = (
            # No-break spaces keep each "label change" pair on one line.
            f"Frente a {previous_period}: "
            f"valor\u00a0{_change(current.amount_cop, previous.amount_cop)}, "
            f"depósitos\u00a0{_change(current.count, previous.count)}"
        )
    else:
        summary = f"No aparecía en {previous_period}"
    return Chart(
        slug="previous-period",
        dimension="Publicación",
        title="Comparación con la publicación anterior",
        measure="amount",
        orientation="horizontal",
        bars=[previous, current],
        summary=summary,
        has_total=False,
    )


def current_publication_charts(
    deposits: list[Deposit], periods: list[str], current_period: str
) -> list[Chart] | None:
    """The compact charts for the "Última publicación" block. `deposits` is
    the party's full history: the comparison needs the previous publication;
    every other chart is the history's own aggregation over the latest
    publication only. Same threshold, on the latest publication's count."""
    current_deposits = [deposit for deposit in deposits if deposit.period == current_period]
    if len(current_deposits) < min_findings():
        return None
    comparison = by_previous_period(deposits, periods, current_period)
    return [
        *([comparison] if comparison else []),
        by_department(current_deposits),
        by_amount_range(current_deposits),
    ]


def history_charts(
    deposits: list[Deposit], periods: list[str], current_period: str | None
) -> list[Chart] | None:
    """The history's charts, or None below `min_findings()` deposits — the
    caller then renders no chart section at all."""
    if len(deposits) < min_findings():
        return None
    return [
        by_period(deposits, periods, current_period),
        by_department(deposits),
        by_amount_range(deposits),
    ]


# THE DETAIL PAGE'S CHART TABS (D30)
#
# The detail page shows each block's charts as tabs, each opening with one
# plain sentence read off the same aggregation — never a new figure, never a
# court name. `money` formats amounts the way the page does (masked on a
# natural person's page), so a sentence never shows more than the page does.

BIG_DEPOSIT_COP = 10_000_000

TAB_LABELS = {
    "period": "Evolución",
    "department": "Por departamento",
    "amount-range": "Por rango de valor",
}


@dataclass(frozen=True)
class ChartTab:
    chart: Chart
    label: str
    insight: str


def _deposit_word(count: int) -> str:
    return f"{count:,}".replace(",", ".") + (" depósito" if count == 1 else " depósitos")


def _share(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def department_insight(chart: Chart, scope: str, money: Callable[[int], str]) -> str:
    """ "Bogotá D.C. concentra $ X en N depósitos, el P % del valor publicado."."""
    top = next((bar for bar in chart.bars if bar.label not in (OTHERS, NO_DATA)), None)
    if top is None:
        return ""
    return (
        f"{top.label} concentra {money(top.amount_cop)} en {_deposit_word(top.count)}, "
        f"el {_share(top.amount_cop, chart.total_amount_cop)}\u00a0% del valor {scope}."
    )


def range_insight(deposits: list[Deposit], scope: str, money: Callable[[int], str]) -> str:
    """How much of the value sits in the few deposits over $ 10 M — or, when
    there are none, how many are under $ 1 M."""
    total = sum(deposit.amount_cop for deposit in deposits)
    big = [deposit for deposit in deposits if deposit.amount_cop >= BIG_DEPOSIT_COP]
    if big:
        amount = sum(deposit.amount_cop for deposit in big)
        verb = "suma" if len(big) == 1 else "suman"
        return (
            f"{_deposit_word(len(big))} de más de $\u00a010\u00a0M {verb} {money(amount)}, "
            f"el {_share(amount, total)}\u00a0% del valor {scope}."
        )
    small = sum(1 for deposit in deposits if deposit.amount_cop < 1_000_000)
    return (
        f"Ningún depósito supera $\u00a010\u00a0M; {small:,} de {len(deposits):,} son de "
        "menos de $\u00a01\u00a0M.".replace(",", ".")
    )


def period_insight(chart: Chart, money: Callable[[int], str]) -> str:
    """The evolution chart's summary plus its highest-value publication."""
    top = max(chart.bars, key=lambda bar: bar.amount_cop)
    return (
        f"{chart.summary}. El valor más alto se publicó en {top.label}: "
        f"{money(top.amount_cop)} en {_deposit_word(top.count)}."
    )


def chart_tabs(
    charts: list[Chart] | None,
    deposits: list[Deposit],
    scope: str,
    money: Callable[[int], str],
) -> list[ChartTab] | None:
    """`charts` (a block's, already past the threshold) as tabs: the
    publication's own breakdowns first, then the comparison with the one
    before. `deposits` are the block's own deposits (what `charts` adds up)."""
    if not charts:
        return None
    tabs = []
    for chart in charts:
        if chart.slug == "previous-period":
            continue
        if chart.slug == "period":
            insight = period_insight(chart, money)
        elif chart.slug == "department":
            insight = department_insight(chart, scope, money)
        else:
            insight = range_insight(deposits, scope, money)
        tabs.append(ChartTab(chart, TAB_LABELS.get(chart.slug, chart.title), insight))
    for chart in charts:
        if chart.slug == "previous-period":
            label = "Frente a " + chart.bars[0].label
            tabs.append(ChartTab(chart, label, chart.summary + "."))
    return tabs


# THE DETAIL PAGE'S INDICATORS AND CARDS (D31)
#
# The redesigned detail page reads its indicator subtitles and its two kinds
# of chart card off the same aggregations as above — never a new figure.


@dataclass(frozen=True)
class PeriodChange:
    """A publication next to the one right before it in the corpus."""

    previous_period: str
    # Signed es-CO percentages ("−26,9 %"), or None when the party did not
    # appear in the previous publication (nothing to compare against).
    amount_change: str | None
    count_change: str | None


def period_change(deposits: list[Deposit], periods: list[str], period: str) -> PeriodChange | None:
    """`by_previous_period`'s comparison, as the two indicators' subtitles."""
    chart = by_previous_period(deposits, periods, period)
    if chart is None:
        return None
    previous, current = chart.bars
    if not previous.count:
        return PeriodChange(previous.label, None, None)
    return PeriodChange(
        previous.label,
        _change(current.amount_cop, previous.amount_cop),
        _change(current.count, previous.count),
    )


@dataclass(frozen=True)
class TopGroup:
    label: str
    share: int  # percent of the value, rounded


def top_department(deposits: list[Deposit]) -> TopGroup | None:
    """The department holding the most value, with its share — the
    department chart's first real bar (never "Otros" or "Sin dato")."""
    chart = by_department(deposits)
    top = next((bar for bar in chart.bars if bar.label not in (OTHERS, NO_DATA)), None)
    if top is None:
        return None
    return TopGroup(top.label, _share(top.amount_cop, chart.total_amount_cop))


def big_deposit_count(deposits: list[Deposit]) -> int:
    """Deposits of $ 10 M or more — the amount-range insight's threshold."""
    return sum(1 for deposit in deposits if deposit.amount_cop >= BIG_DEPOSIT_COP)


def masked_tabs(tabs: list[ChartTab] | None, masked: bool) -> list[ChartTab] | None:
    """`tabs` with their charts' amounts masked on a natural person's page."""
    if not tabs or not masked:
        return tabs
    return [
        dataclasses.replace(tab, chart=dataclasses.replace(tab.chart, amounts_masked=True))
        for tab in tabs
    ]


def distribution_tabs(
    deposits: list[Deposit], scope: str, money: Callable[[int], str], masked: bool = False
) -> list[ChartTab] | None:
    """The "Distribución" card: department and amount range of `deposits`,
    or None below `min_findings()`. `money` formats the sentences' amounts;
    `masked` (a natural person) masks the charts' own."""
    if len(deposits) < min_findings():
        return None
    tabs = chart_tabs([by_department(deposits), by_amount_range(deposits)], deposits, scope, money)
    return masked_tabs(tabs, masked)


def evolution_tabs(
    deposits: list[Deposit], periods: list[str], highlighted: str | None, masked: bool = False
) -> list[ChartTab]:
    """The "Evolución por publicación" card: one column per publication,
    measured by value and by deposit count, the latest one highlighted.
    The caller applies the threshold (on the history's own deposits)."""
    chart = by_period(deposits, periods, highlighted)
    by_amount = dataclasses.replace(chart, measure="amount")
    return masked_tabs([ChartTab(by_amount, "Valor", ""), ChartTab(chart, "Depósitos", "")], masked)
