"""Per-IP limit on document-number searches (the per-query pages).

Every radar's per-query page and /resultados/ share one budget per client
(`settings.SEARCH_RATE_LIMITS`, e.g. 20 a minute and 200 a day): alternating
between pages doesn't widen it. What is counted is a *distinct document
number* per window, not a request: reloading, opening a history tab
(`?pub=`) or going from /resultados/ to a radar's detail for the same number
costs nothing, so normal use is never throttled; harvesting means many
different numbers, and every one of those counts.

Each counted search is a `SearchRateEntry` row in the database, so every
gunicorn worker and every instance shares the count. Rows hold an HMAC of
the client network and of the number, never either in clear, and are
deleted once older than the longest window. If the database fails, the
search is served (fail open): the limit protects the data, it must never
take the search down.
"""

import functools
import hashlib
import hmac
import ipaddress
import logging
import random
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError
from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone

from .models import SearchRateEntry

logger = logging.getLogger(__name__)


def client_network(request) -> str | None:
    """The client's address as seen by the outermost trusted proxy, or None
    when it can't be determined (then the request is not limited).

    Each trusted proxy appends the address it received the request from to
    X-Forwarded-For, so the real client is the entry right before the last
    `SEARCH_RATE_LIMIT_TRUSTED_PROXIES` hops; anything to its left was
    written by the client and is ignored (a spoofed header can't pick the
    key). IPv6 is bucketed by /64, the block one subscriber usually holds,
    so rotating addresses inside it doesn't reset the count.
    """
    proxies = settings.SEARCH_RATE_LIMIT_TRUSTED_PROXIES
    chain = [
        part.strip()
        for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
        if part.strip()
    ]
    chain.append(request.META.get("REMOTE_ADDR", ""))
    if len(chain) <= proxies:
        return None
    try:
        address = ipaddress.ip_address(chain[-(proxies + 1)])
    except ValueError:
        return None
    if proxies and (address.is_private or address.is_loopback):
        # Behind proxies the client is a public address; a private one means
        # the proxy count is wrong and every visitor would share one bucket.
        logger.warning(
            "search rate limit: client resolved to %s; check SEARCH_RATE_LIMIT_TRUSTED_PROXIES",
            address,
        )
        return None
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def login_client(request) -> str:
    """The client the admin login lockout counts by (AXES_CLIENT_IP_CALLABLE).
    When it can't be told from the proxies, the connecting address: a login
    must always be limited, even if that means a shared bucket."""
    network = client_network(request)
    if network is None:
        return request.META.get("REMOTE_ADDR", "")
    return network.split("/")[0]


def _digest(value: str) -> str:
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()[:32]


def check(request, document_number: str) -> int | None:
    """Count this search; return None to serve it, or the seconds until the
    window that blocks it lets one more through.

    Sliding windows over `SearchRateEntry` rows: a number the client already
    searched within the longest window is free; a new one is refused while
    any window is full, and recorded otherwise. Two requests racing past the
    count can overshoot by the number in flight, never reset it.
    """
    limits = settings.SEARCH_RATE_LIMITS
    if not limits:
        return None
    network = client_network(request)
    if network is None:
        return None
    number = "".join(c for c in document_number if c.isdigit()) or document_number
    client, searched = _digest(network), _digest(number)
    now = timezone.now()
    longest = max(seconds for _, seconds in limits)
    try:
        mine = SearchRateEntry.objects.filter(
            client=client, created_at__gt=now - timedelta(seconds=longest)
        )
        if mine.filter(document=searched).exists():
            return None
        counts = mine.aggregate(
            **{
                f"w{seconds}": Count(
                    "pk", filter=Q(created_at__gt=now - timedelta(seconds=seconds))
                )
                for _, seconds in limits
            }
        )
        for limit, seconds in limits:
            if counts[f"w{seconds}"] >= limit:
                window = mine.filter(created_at__gt=now - timedelta(seconds=seconds))
                oldest = window.order_by("created_at").values_list("created_at", flat=True)[
                    max(0, counts[f"w{seconds}"] - limit)
                ]
                return max(1, int((oldest + timedelta(seconds=seconds) - now).total_seconds()) + 1)
        SearchRateEntry.objects.create(client=client, document=searched, created_at=now)
        if random.random() < 0.01:
            SearchRateEntry.objects.filter(
                created_at__lte=now - timedelta(seconds=longest)
            ).delete()
    except DatabaseError:
        logger.exception("search rate limit: database unavailable, search served unlimited")
    return None


def limit_searches(view):
    """Apply the search budget to a per-query view (`?nit=`)."""

    @functools.wraps(view)
    def wrapped(request, *args, **kwargs):
        document_number = request.GET.get("nit", "").strip()
        if document_number:
            retry_after = check(request, document_number)
            if retry_after is not None:
                response = render(
                    request,
                    "home/rate_limited.html",
                    {
                        "active_nav": None,
                        "page_title": "Demasiadas consultas - Amud Technologies",
                        "page_description": "Límite temporal de consultas.",
                        "retry_soon": retry_after <= 3600,
                    },
                    status=429,
                )
                response["Retry-After"] = str(retry_after)
                return response
        return view(request, *args, **kwargs)

    return wrapped
