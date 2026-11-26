import dataclasses
from urllib.parse import quote, urlencode

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from home.templatetags.home_extras import cop_for

from . import core_cache, corpus_stats, history, insights, party_search, preview, radar

# How the WhatsApp message names the number, by `party.document_type`.
_DOCUMENT_REFERENCE = {"legal_entity": "el NIT", "natural_person": "la cédula"}


def _whatsapp(party_result, request_text: str) -> str:
    """wa.me link with a message that already names the number consulted,
    so whoever answers knows the case without asking."""
    reference = _DOCUMENT_REFERENCE.get(party_result.document_type, "el número")
    message = (
        f"Hola, consulté {reference} {party_result.document_number} en Amud "
        f"Technologies y quiero {request_text}."
    )
    return f"https://wa.me/{settings.CONTACT_WHATSAPP_NUMBER}?text={quote(message)}"


def _whatsapp_url(party_result, many: bool = True) -> str:
    """The open-window call to action (D29, D30): detail and verification."""
    found = (
        "los depósitos judiciales encontrados" if many else "el depósito judicial encontrado"
    )
    return _whatsapp(party_result, f"solicitar el detalle y la verificación de {found}")


def _whatsapp_history_url(party_result) -> str:
    """The history's contact, whatever the window state (D29)."""
    return _whatsapp(party_result, "información sobre los depósitos de publicaciones anteriores")


def _service_ld(request) -> dict:
    """schema.org Service for this landing — only what the page itself shows:
    the radar, its provider, Colombia, and the free aggregated lookup."""
    site = request.build_absolute_uri("/")
    return {
        "@context": "https://schema.org",
        "@type": "Service",
        "name": "Radar de depósitos judiciales",
        "serviceType": "Identificación de depósitos judiciales sin reclamar",
        "description": radar.spec.problem,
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
    """Landing page for the radar: what it is, the legal terms, aggregate figures."""
    legacy_document_number = request.GET.get("nit", "").strip()
    if legacy_document_number:
        # The party detail used to render on this page; keep old links working.
        detail_url = reverse("judicial_deposits:detail")
        return redirect(f"{detail_url}?nit={quote(legacy_document_number)}")

    context = {
        "active_nav": "judicial_deposits",
        "page_title": (
            "Depósitos judiciales sin reclamar: consulte por NIT o cédula — Amud Technologies"
        ),
        "page_description": (
            "Consulte gratis con su NIT o cédula si aparece en los listados de "
            "depósitos judiciales sin reclamar de la Rama Judicial. Qué son, "
            "qué plazos aplican y cómo reclamarlos."
        ),
        "crumbs": [
            ("Inicio", reverse("home:index")),
            ("Radares", reverse("home:index") + "#radares"),
            (radar.spec.name, None),
        ],
        "service_ld": _service_ld(request),
        "radar_slug": radar.spec.slug,
    }
    context["stats"] = radar.card_stats()
    if core_cache.is_synced():
        context["observation_count"] = party_search.total_observation_count()
        context["corpus_charts"] = corpus_stats.corpus_charts()
    return render(request, "judicial_deposits/index.html", context)


def detail(request):
    """This radar's detail for one document number (D29, D30): the latest
    publication (or, when absent from it, the last one it appears in) as the
    page's lead block, with the open-window call to action beside it and a
    masked preview of its largest deposits; then the history with its charts.
    No match: what was searched, a new search and what to check first."""
    raw_document_number = request.GET.get("nit", "").strip()
    if not raw_document_number:
        return redirect("judicial_deposits:index")

    context = {
        "active_nav": "judicial_deposits",
        "page_title": "Depósitos judiciales de su consulta — Amud Technologies",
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
    party_result = party_search.search_party(raw_document_number)
    context["party_result"] = party_result
    if not party_result:
        context["searched_number"] = party_search.normalize_document_number(raw_document_number)
        context["corpus_publications"] = len(periods)
        context["corpus_deposits"] = party_search.total_observation_count()
        return render(request, "judicial_deposits/detail.html", context)
    # A natural person's amounts show only their first two digits.
    masked = _is_natural_person(party_result)
    context["mask_amounts"] = masked

    def money(amount_cop: int) -> str:
        return cop_for(amount_cop, masked)

    current = party_search.current_publication(party_result, latest_period)
    context["current"] = current
    context["first_appearance"] = party_search.is_first_appearance(party_result, latest_period)
    # The lead block: the latest publication, or else the last one it appears in.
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
        context["claimable"] = hero is current and current.claimable
        context["whatsapp_url"] = _whatsapp_url(party_result, many)
        days_left = hero.business_days_left if context["claimable"] else None
        if days_left and days_left <= CLAIM_WINDOW_DAYS:
            elapsed = CLAIM_WINDOW_DAYS - days_left
            context["window_segments"] = [index < elapsed for index in range(CLAIM_WINDOW_DAYS)]
        context["window_days"] = CLAIM_WINDOW_DAYS
        if context["claimable"]:
            context["deposit_preview"] = preview.build_preview(summary.deposits, masked=masked)
        context["hero_tabs"] = insights.chart_tabs(
            insights.current_publication_charts(party_result.deposits, periods, hero.period),
            summary.deposits,
            "publicado",
            money,
        )
    context["whatsapp_history_url"] = _whatsapp_history_url(party_result)
    _add_history(request, context, party_result, periods, latest_period, money)

    return render(request, "judicial_deposits/detail.html", context)


# A publication's claim window: 20 business days (Law 1743 of 2014, §2).
CLAIM_WINDOW_DAYS = 20


def _pct(part: int, whole: int) -> str:
    """A bar width for the role split, as a CSS-safe decimal ("97.2")."""
    return f"{100 * part / whole:.1f}" if whole else "0"


def _is_natural_person(party_result) -> bool:
    """A natural person's page masks every column of its deposit tables."""
    return party_result.document_type == "natural_person"


# `pub` value that keeps every publication closed (overrides the default).
CLOSED = "ninguna"


def _add_history(request, context, party_result, periods, latest_period, money) -> None:
    """The "Publicaciones anteriores" block: every publication except the
    latest one (its deposits are the block above), its chart tabs, and the
    per-publication list (three deposits each) driven by the query string
    (history.py)."""
    previous = [d for d in party_result.deposits if d.period != latest_period]
    summary = dataclasses.replace(party_result, deposits=previous)
    context["history_summary"] = summary
    if not previous:
        return
    previous_periods = [p for p in periods if p != latest_period]
    context["history_tabs"] = insights.chart_tabs(
        insights.history_charts(previous, previous_periods, None), previous, "histórico", money
    )

    groups = history.publication_groups(previous)
    context["history_appearances"] = len(groups)
    context["history_publications"] = len(previous_periods)
    if groups:
        context["history_first_period"] = groups[-1].period
        context["history_last_period"] = groups[0].period
    # Only the most recent publications are listed; the older ones are a
    # count behind the history's contact (D29).
    visible = groups[: history.VISIBLE_PUBLICATIONS]
    hidden = groups[len(visible) :]
    # The most recent publication opens by default. Closing it sends
    # pub=ninguna, which matches no publication, so nothing reopens.
    opened = request.GET.get("pub") if "pub" in request.GET else (
        visible[0].period if visible else None
    )
    if not any(group.period == opened for group in visible):
        opened = None

    def url(**params) -> str:
        query = urlencode({"nit": party_result.document_number, **params})
        return f"{reverse('judicial_deposits:detail')}?{query}#jd-publicaciones"

    context["publication_rows"] = [
        {
            "group": group,
            "open": group.period == opened,
            "url": url(pub=CLOSED if group.period == opened else group.period),
        }
        for group in visible
    ]
    context["hidden_publications"] = len(hidden)
    if hidden:
        context["hidden_first_period"] = hidden[-1].period
        context["hidden_last_period"] = hidden[0].period
    # The history's contact promises an analysis only where there is enough
    # to analyse (the charts' own threshold) and never for a natural person.
    context["history_offers_analysis"] = (
        not _is_natural_person(party_result) and len(previous) >= insights.min_findings()
    )
    if opened:
        rows = history.publication_sample(
            previous, opened, masked=_is_natural_person(party_result)
        )
        group = next(group for group in visible if group.period == opened)
        context["history_rows"] = rows
        context["history_total"] = group.deposit_count
        context["history_remaining_count"] = group.deposit_count - len(rows)
        context["history_remaining_amount"] = group.amount_cop - sum(r.amount_cop for r in rows)
