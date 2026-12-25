"""The detail page's "Publicaciones anteriores" list: one summary row per
publication, and, when one of the most recent is opened, its three largest
deposits.

Built server-side per request from the visitor's query string (`pub`),
so the page never ships a party's whole history: a NIT with 1.400+
deposits still renders three rows. The sample is
built and masked by preview.py, exactly like the first scope's preview
(D29, D50); the counterparty is never shown.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import party_search, preview
from .party_search import Deposit

# Publications listed (the most recent), each opening to a sample of its
# deposits (D29, D31); the rest only behind "Consultar el histórico".
VISIBLE_PUBLICATIONS = 3


@dataclass(frozen=True)
class PublicationGroup:
    period: str
    closes_on: date | None
    deposit_count: int
    court_count: int
    amount_cop: int
    # False when the publication carries no judicial account at all
    # (2018-1, 2018-2): its court count then means nothing.
    has_court_accounts: bool = True


def publication_groups(deposits: list[Deposit]) -> list[PublicationGroup]:
    """One group per publication, newest first. Deposits with no known
    period are left out of the list (they still count in the totals)."""
    by_period: dict[str, list[Deposit]] = {}
    for deposit in deposits:
        if deposit.period:
            by_period.setdefault(deposit.period, []).append(deposit)
    groups = []
    for period in sorted(by_period, reverse=True):
        members = by_period[period]
        window = party_search.claim_window(period)
        groups.append(
            PublicationGroup(
                period=period,
                closes_on=window.closes_on if window else None,
                deposit_count=len(members),
                court_count=len({d.court_account or d.court_office for d in members}),
                amount_cop=sum(d.amount_cop for d in members),
                has_court_accounts=any(d.court_account for d in members),
            )
        )
    return groups


def publication_sample(
    deposits: list[Deposit], period: str, masked: bool = False
) -> preview.DepositPreview | None:
    """A publication's three largest deposits, masked by the same rules as
    the first scope's preview (D50): otherwise this list would show in clear
    what the preview of the same publication hides."""
    return preview.build_preview([d for d in deposits if d.period == period], masked=masked)
