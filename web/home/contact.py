"""Links to the contact page that carry the number consulted (D48), and the
message that page then writes in the visitor's own email or WhatsApp.

The link holds only the number, its type and which page it came from, never
the message itself: the text is always one of ours."""

from urllib.parse import urlencode

from django.http import QueryDict
from django.urls import reverse

from . import radars

# How a message names the number, by the link's `tipo`.
_REFERENCES = {"nit": "el NIT", "cedula": "la cédula"}
_KINDS = {"legal_entity": "nit", "natural_person": "cedula"}
_MIN_DIGITS, _MAX_DIGITS = 5, 15


def contact_url(
    document_number: str,
    *,
    radar: str = "",
    document_type: str | None = None,
    found: bool = False,
    report: bool = False,
) -> str:
    params = {"nit": document_number}
    if document_type in _KINDS:
        params["tipo"] = _KINDS[document_type]
    if radar:
        params["radar"] = radar
    if found:
        params["hallazgos"] = "1"
    if report:
        params["informe"] = "1"
    return f"{reverse('home:contact')}?{urlencode(params)}"


def read_message(params: QueryDict) -> tuple[str, str]:
    """(number, message) for the contact page; both empty without a number."""
    raw = params.get("nit", "")
    number = "".join(c for c in raw if c in "0123456789")
    if not _MIN_DIGITS <= len(number) <= _MAX_DIGITS:
        return "", ""
    reference = f"{_REFERENCES.get(params.get('tipo', ''), 'el número')} {number}"
    spec = radars.get_radar(params.get("radar", ""))
    if spec and spec.contact_message:
        return number, spec.contact_message(
            reference, params.get("hallazgos") == "1", params.get("informe") == "1"
        )
    return number, (
        f"Hola, consulté {reference} en Amud Technologies, no aparecieron "
        "hallazgos y quiero revisar si tengo recursos a mi favor."
    )
