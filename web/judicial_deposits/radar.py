"""This radar's registration with the site shell (see home/radars.py)."""

from urllib.parse import quote

from django.urls import reverse
from home.radars import RadarMatch, RadarSpec

from . import core_cache, party_search


def search(raw_document_number: str) -> RadarMatch | None:
    result = party_search.search_party(raw_document_number)
    if result is None:
        return None
    # Same figures as the detail page's "Última publicación" panel (both come
    # from `party_search.current_publication`): claimable only when the party
    # is in the corpus-wide latest publication and its window is still open.
    latest_period = party_search.latest_published_period()
    current = party_search.current_publication(result, latest_period)
    claim_status = current.status if current else None
    first_appearance = party_search.is_first_appearance(result, latest_period)
    claimable = None
    if current and current.claimable:
        claimable = {
            "period": current.period,
            "count": current.summary.deposit_count,
            "amount_cop": current.summary.total_amount_cop,
            "closes_on": current.window.closes_on,
            "business_days_left": current.business_days_left,
        }
    detail_url = reverse("judicial_deposits:detail")
    return RadarMatch(
        document_number=result.document_number,
        party_name=result.party_name,
        source_declared_name=result.source_declared_name,
        document_type=result.document_type,
        rues_active=result.rues_active,
        finding_count=result.deposit_count,
        total_amount_cop=result.total_amount_cop,
        detail_url=f"{detail_url}?nit={quote(result.document_number)}",
        extra={
            "claim_status": claim_status,
            "claimable": claimable,
            "first_appearance": first_appearance,
        },
    )


def contact_message(reference: str, found: bool, report: bool) -> str:
    """What the contact page writes for someone coming from the detail page,
    so whoever answers knows the case. Never a promise of a finding."""
    if found and report:
        return (
            f"Hola, consulté {reference} en Amud Technologies y quiero solicitar el "
            "informe completo de los depósitos encontrados."
        )
    if found:
        return (
            f"Hola, consulté {reference} en Amud Technologies y quiero conocer más "
            "detalles sobre los depósitos encontrados y recibir más información "
            "sobre sus servicios."
        )
    return (
        f"Hola, consulté {reference} en Amud Technologies, no aparecieron depósitos "
        "judiciales y quiero revisar si tengo alguno."
    )


spec = RadarSpec(
    slug="depositos-judiciales",
    name="Depósitos judiciales",
    problem=(
        "Dinero constituido en procesos judiciales que prescribe a favor de la "
        "Nación si no se reclama dentro del plazo legal."
    ),
    identifies=(
        "Depósitos que la Rama Judicial publica como no reclamados, con el "
        "despacho, el valor y la identificación de las partes."
    ),
    audience=("Empresas y personas, y también los profesionales que gestionan recuperaciones."),
    landing_url_name="judicial_deposits:index",
    results_row_template="judicial_deposits/_results_row.html",
    search=search,
    is_available=core_cache.is_synced,
    card_template="judicial_deposits/_card.html",
    contact_message=contact_message,
    private_url_names=("judicial_deposits:detail",),
)
