import dataclasses
from urllib.parse import quote, urlencode

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from home.ratelimit import limit_searches
from home.templatetags.home_extras import cop, cop_for, es_co_number, masks_party

from . import core_cache, corpus_stats, history, insights, party_search, preview, radar

# How the WhatsApp message names the number, by `party.document_type`.
_DOCUMENT_REFERENCE = {"legal_entity": "el NIT", "natural_person": "la cédula"}


def _wa_me(message: str) -> str:
    """wa.me link to Amud's WhatsApp number with `message` prefilled."""
    return f"https://wa.me/{settings.CONTACT_WHATSAPP_NUMBER}?text={quote(message)}"


def _whatsapp(party_result, request_text: str) -> str:
    """wa.me link with a message that already names the number consulted,
    so whoever answers knows the case without asking."""
    reference = _DOCUMENT_REFERENCE.get(party_result.document_type, "el número")
    message = (
        f"Hola, consulté {reference} {party_result.document_number} en Amud "
        f"Technologies y quiero {request_text}."
    )
    return _wa_me(message)


def _millions(count: int) -> str:
    """1.270.000 → "1,27 M"."""
    return f"{es_co_number(count / 1_000_000, 2)}\u00a0M"


def _whatsapp_no_match_url(document_number: str) -> str:
    """The no-match page's contact (D32): nothing was found, so the message
    names the number and asks to look into it — never a promise of a finding."""
    message = (
        f"Hola, consulté el número {document_number} en Amud Technologies, no "
        "aparecieron depósitos judiciales y quiero revisar si tengo alguno."
    )
    return _wa_me(message)


def _whatsapp_landing_url() -> str:
    """The landing's contact (D32), in its «Con Amud» column. Nobody has
    searched a number yet, so the message names the radar, not a number."""
    message = "Hola, quiero conocer los servicios de Amud sobre depósitos judiciales."
    return _wa_me(message)


def _whatsapp_services_url(party_result) -> str:
    """The services section's contact (D31), on every result — the page's only
    WhatsApp link, so it asks about both the deposits found and the services."""
    return _whatsapp(
        party_result,
        "conocer más detalles sobre los depósitos encontrados y recibir más "
        "información sobre sus servicios",
    )


def _service_ld(request) -> dict:
    """schema.org Service for this landing — only what the page itself shows:
    the radar, its provider, Colombia, and the free aggregated lookup."""
    site = request.build_absolute_uri("/")
    return {
        "@context": "https://schema.org",
        "@type": "Service",
        "name": "Radar de depósitos judiciales",
        "alternateName": "Consulta de títulos judiciales",
        "serviceType": "Consulta de depósitos judiciales",
        "description": (
            "Consulta gratuita por NIT o cédula de los depósitos judiciales "
            "susceptibles de prescripción: valor, despacho, periodo, rol procesal "
            "y plazo para reclamar."
        ),
        "url": request.build_absolute_uri(reverse("judicial_deposits:index")),
        "provider": {"@id": site + "#organization"},
        "areaServed": {"@type": "Country", "name": "Colombia"},
        "offers": {
            "@type": "Offer",
            "name": "Consulta gratuita",
            "description": (
                "Resumen agregado de los depósitos identificados para un NIT o una cédula."
            ),
            "price": "0",
            "priceCurrency": "COP",
        },
    }


def index(request):
    """Landing page for the radar (D32): its own search, the latest
    publication and its claim window, the legal timeline, the corpus figures,
    claiming directly or with Amud, and the questions people ask."""
    legacy_document_number = request.GET.get("nit", "").strip()
    if legacy_document_number:
        # The party detail used to render on this page; keep old links working.
        detail_url = reverse("judicial_deposits:detail")
        return redirect(f"{detail_url}?nit={quote(legacy_document_number)}")

    context = {
        "active_nav": "judicial_deposits",
        # Under 60 characters so the results page shows it whole; the brand
        # is left out here (search results already show the site name).
        "page_title": "Consulta de depósitos judiciales por NIT o cédula - Amud Technologies",
        "page_description": (
            "Consulte gratis y sin registro si un NIT o una cédula figura en "
            "depósitos judiciales sin reclamar, susceptibles de prescripción. "
            "Plazos de la Ley 1743 de 2014."
        ),
        "crumbs": [
            ("Inicio", reverse("home:index")),
            ("Soluciones", reverse("home:about") + "#soluciones"),
            (radar.spec.name, None),
        ],
        "service_ld": _service_ld(request),
        "radar_slug": radar.spec.slug,
    }
    context["whatsapp_url"] = _whatsapp_landing_url()
    if not core_cache.is_synced():
        return render(request, "judicial_deposits/index.html", context)

    # The latest publication and its claim window, precomputed at sync (D32).
    latest = corpus_stats.latest_publication()
    context["latest"] = latest
    if latest:
        window = party_search.claim_window(latest.period)
        claimable = party_search.claim_status(window) == "reclamable"
        context["latest_window"] = window
        context["latest_claimable"] = claimable
        context["window_days"] = CLAIM_WINDOW_DAYS
        if claimable:
            days_left = party_search.business_days_left(window.closes_on)
            context["latest_days_left"] = days_left
            if days_left <= CLAIM_WINDOW_DAYS:
                context["window_segments"] = _window_segments(days_left)

    charts = corpus_stats.corpus_charts()
    if charts:
        latest_year = latest.period.split("-")[0] if latest else None
        evolution, distribution = corpus_stats.landing_tabs(charts, latest_year, cop)
        context.update(
            corpus_charts=charts,
            evolution_tabs=evolution,
            distribution_tabs=distribution,
            latest_year=latest_year,
            corpus_deposit_count=charts[0].total_count,
            corpus_amount_cop=charts[0].total_amount_cop,
            corpus_court_count=party_search.total_court_count(),
            corpus_party_label=_millions(party_search.total_party_count()),
        )
    return render(request, "judicial_deposits/index.html", context)


@limit_searches
def detail(request):
    """This radar's detail for one document number (D29, D30, D31): two
    scopes behind tabs — the latest publication (or, when absent from it,
    the last one it appears in) and the previous publications — each with
    its indicators, procedural-role split and cards; then how to read the
    result, the open-window call to action and Amud's services.
    No match: what was searched, a new search and what to check first."""
    raw_document_number = request.GET.get("nit", "").strip()
    if not raw_document_number:
        return redirect("judicial_deposits:index")

    context = {
        "active_nav": "judicial_deposits",
        "page_title": "Depósitos judiciales de su consulta - Amud Technologies",
        "page_description": "Detalle de la consulta en el radar de depósitos judiciales.",
        "raw_document_number": raw_document_number,
        "results_url": f"{reverse('home:results')}?nit={quote(raw_document_number)}",
    }
    if not core_cache.is_synced():
        context["cache_unavailable"] = True
        return render(request, "judicial_deposits/detail.html", context)

    latest_period = party_search.latest_published_period()
    context["latest_period"] = latest_period
    periods = party_search.published_periods()
    if periods:
        context["coverage_first"], context["coverage_last"] = periods[0], periods[-1]
    latest_window = party_search.claim_window(latest_period)
    # «Vigente» only while the latest publication's window is open; once it
    # closes the copy says «última publicación», never «vigente» next to
    # «Plazo vencido».
    context["latest_claimable"] = party_search.claim_status(latest_window) == "reclamable"
    party_result = party_search.search_party(raw_document_number)
    context["party_result"] = party_result
    if not party_result:
        context["searched_number"] = party_search.normalize_document_number(raw_document_number)
        context["latest_window"] = latest_window
        context["whatsapp_none_url"] = _whatsapp_no_match_url(context["searched_number"])
        return render(request, "judicial_deposits/detail.html", context)
    # A masked party's amounts show only their first two digits.
    masked = _is_masked(party_result)
    context["mask_amounts"] = masked

    def money(amount_cop: int) -> str:
        return cop_for(amount_cop, masked)

    current = party_search.current_publication(party_result, latest_period)
    context["current"] = current
    context["first_appearance"] = party_search.is_first_appearance(party_result, latest_period)
    # The first scope: the latest publication, or else the last one it appears in.
    hero = current
    if current is None and party_result.last_period:
        hero = party_search.publication(party_result, party_result.last_period)
    context["hero"] = hero
    if hero:
        summary = hero.summary
        many = summary.deposit_count > 1
        context["hero_many"] = many
        total = summary.total_amount_cop
        context["plaintiff_pct"] = _pct(summary.plaintiff_amount_cop, total)
        context["defendant_pct"] = _pct(summary.defendant_amount_cop, total)
        context["plaintiff_share"] = _share(summary.plaintiff_amount_cop, total)
        context["defendant_share"] = _share(summary.defendant_amount_cop, total)
        context["claimable"] = hero is current and current.claimable
        days_left = hero.business_days_left if context["claimable"] else None
        if days_left and days_left <= CLAIM_WINDOW_DAYS:
            context["window_segments"] = _window_segments(days_left)
        context["window_days"] = CLAIM_WINDOW_DAYS
        if context["claimable"]:
            context["deposit_preview"] = preview.build_preview(summary.deposits, masked=masked)
        context["hero_change"] = insights.period_change(party_result.deposits, periods, hero.period)
        context["hero_top_department"] = insights.top_department(summary.deposits)
        context["hero_tabs"] = insights.distribution_tabs(
            summary.deposits, "publicado", money, masked=masked
        )
    context["whatsapp_services_url"] = _whatsapp_services_url(party_result)
    _add_history(request, context, party_result, periods, latest_period, money)
    # The history scope opens first when the visitor just opened or closed
    # one of its publications (the list is driven by the query string).
    context["history_first"] = "pub" in request.GET or not hero
    # With nothing to claim in the latest publication, the previous ones lead:
    # their tab goes left and opens first.
    context["history_lead"] = not context.get("claimable") and bool(
        context["history_summary"].deposits
    )
    context["has_history"] = (
        bool(context["history_summary"].deposits) or context["first_appearance"]
    )

    return render(request, "judicial_deposits/detail.html", context)


# A publication's claim window: 20 business days (Law 1743 of 2014, §2).
CLAIM_WINDOW_DAYS = 20


def _window_segments(days_left: int) -> list[bool]:
    """The window's 20 business-day segments, True for each one elapsed."""
    elapsed = CLAIM_WINDOW_DAYS - days_left
    return [index < elapsed for index in range(CLAIM_WINDOW_DAYS)]


def _pct(part: int, whole: int) -> str:
    """A bar width for the role split, as a CSS-safe decimal ("97.2")."""
    return f"{100 * part / whole:.1f}" if whole else "0"


def _share(part: int, whole: int) -> str:
    """The role split's share as es-CO copy ("97,2")."""
    return _pct(part, whole).replace(".", ",")


def _is_masked(party_result) -> bool:
    """A masked party's page (a natural person, or an unclassified number
    without a company NIT's shape: `masks_party`) masks its name, amounts
    and every column of its deposit tables."""
    return masks_party(party_result.document_type, party_result.document_number)


# `pub` value that keeps every publication closed (overrides the default).
CLOSED = "ninguna"


def _add_history(request, context, party_result, periods, latest_period, money) -> None:
    """The "Publicaciones anteriores" scope: every publication except the
    latest one (its deposits are the first scope), its indicators, the
    evolution and distribution cards (over the whole history), and the list
    of the three most recent publications, each opening to three deposits,
    driven by the query string (history.py)."""
    previous = [d for d in party_result.deposits if d.period != latest_period]
    summary = dataclasses.replace(party_result, deposits=previous)
    context["history_summary"] = summary
    if not previous:
        return
    total = summary.total_amount_cop
    context["history_plaintiff_pct"] = _pct(summary.plaintiff_amount_cop, total)
    context["history_defendant_pct"] = _pct(summary.defendant_amount_cop, total)
    context["history_plaintiff_share"] = _share(summary.plaintiff_amount_cop, total)
    context["history_defendant_share"] = _share(summary.defendant_amount_cop, total)
    context["history_big_count"] = insights.big_deposit_count(previous)
    context["history_top_department"] = insights.top_department(previous)
    masked = _is_masked(party_result)
    context["history_tabs"] = insights.distribution_tabs(
        previous, "histórico", money, masked=masked
    )
    if len(previous) >= insights.min_findings():
        # Evolution over every publication, the latest one included and
        # highlighted, so the history reads against what is open today.
        in_latest = any(d.period == latest_period for d in party_result.deposits)
        context["evolution_tabs"] = insights.evolution_tabs(
            party_result.deposits, periods, latest_period if in_latest else None, masked=masked
        )
        if periods:
            context["evolution_subtitle"] = (
                "Valor y depósitos publicados en cada publicación, "
                f"de {periods[0]} a {periods[-1]}."
            )

    groups = history.publication_groups(previous)
    if groups:
        context["history_first_period"] = groups[-1].period
        context["history_last_period"] = groups[0].period
        span = groups[-1].period
        if groups[0].period != span:
            span += f" a {groups[0].period}"
        context["history_span"] = span
        context["history_peak"] = max(groups, key=lambda group: group.amount_cop)
        closings = [group.closes_on for group in groups if group.closes_on]
        if closings:
            context["history_closed_from"] = min(closings)
            context["history_closed_to"] = max(closings)
    # Only the most recent publications are listed, each opening to its
    # largest deposits (D29, D31); the rest is behind "Consultar el histórico".
    visible = groups[: history.VISIBLE_PUBLICATIONS]
    context["no_court_account_periods"] = sorted(
        group.period for group in visible if not group.has_court_accounts
    )
    expandable = {group.period for group in visible}
    # Older ones exist: the list ends in a data-free placeholder row, never
    # a count of them.
    context["more_publications"] = len(groups) > len(visible)
    # The most recent publication opens by default. Closing it sends
    # pub=ninguna, which matches no publication, so nothing reopens.
    opened = (
        request.GET.get("pub") if "pub" in request.GET else (groups[0].period if groups else None)
    )
    if opened not in expandable:
        opened = None

    def url(**params) -> str:
        query = urlencode({"nit": party_result.document_number, **params})
        return f"{reverse('judicial_deposits:detail')}?{query}#jd-publicaciones"

    context["publication_rows"] = [
        {
            "group": group,
            "expandable": group.period in expandable,
            "open": group.period == opened,
            "url": url(pub=CLOSED if group.period == opened else group.period),
        }
        for group in visible
    ]
    if opened:
        rows = history.publication_sample(previous, opened, masked=masked)
        group = next(group for group in groups if group.period == opened)
        context["history_rows"] = rows
        context["history_total"] = group.deposit_count
        context["history_remaining_count"] = group.deposit_count - len(rows)
        context["history_remaining_amount"] = group.amount_cop - sum(r.amount_cop for r in rows)
