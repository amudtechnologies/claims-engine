import re

from django import template

from home import services

register = template.Library()


@register.simple_tag
def amud_services() -> dict:
    """Amud's services (home/services.py): title, lead and items, the same
    wherever they show."""
    return {"title": services.TITLE, "lead": services.LEAD, "items": services.ITEMS}


@register.filter
def cop(amount: int) -> str:
    """Integer COP formatted with Colombian thousands separators, e.g. $ 84.500.000."""
    return f"$ {amount:,}".replace(",", ".")


@register.filter
def es_co_number(value, decimals: int = 0) -> str:
    """Formats a number the way `toLocaleString("es-CO", ...)` does: "." as the
    thousands separator, "," as the decimal separator."""
    formatted = f"{float(value):,.{int(decimals)}f}"
    return formatted.translate(str.maketrans(",.", ".,"))


_DOCUMENT_TYPE_LABELS = {
    "legal_entity": "Persona jurídica",
    "natural_person": "Persona natural",
}


@register.filter
def document_type_label(document_type: str | None) -> str:
    if document_type is None:
        return "Sin clasificar"
    return _DOCUMENT_TYPE_LABELS.get(document_type, document_type)


_DOCUMENT_NUMBER_LABELS = {
    "legal_entity": "NIT",
    "natural_person": "Cédula",
}


@register.filter
def document_number_label(document_type: str | None) -> str:
    """The field label for a party's document number — "NIT" or "Cédula"
    depending on `document_type`. A RUES miss (`document_type is None`) is a
    permanent-valid unknown state (D26), not evidence of either category, so
    it falls back to the generic "Identificación" rather than guessing."""
    if document_type is None:
        return "Identificación"
    return _DOCUMENT_NUMBER_LABELS.get(document_type, "Identificación")


NAME_MASK = "•••"
# Letters of each word a natural person's name keeps in clear.
NAME_VISIBLE = 2


# A legal entity's NIT: nine digits starting with 8 or 9, with or without
# its check digit. Cédulas almost never take this shape (measured on the
# RUES-classified parties: 99,7 % of legal entities have it, 98,9 % of
# natural persons don't).
_COMPANY_NIT = re.compile(r"[89]\d{8}\d?")


def masks_party(document_type: str | None, document_number: str | None) -> bool:
    """Whether a party's page masks its name, amounts and deposit cells.

    A display decision, never a classification: RUES stays the only source
    of `document_type` (D26). RUES's natural persons are masked and its
    legal entities are not; an unclassified number is shown in full only
    when it has a company NIT's shape. Every other unclassified number —
    most cédulas, which RUES never resolves — is masked like a natural
    person: the safe error is masking a company."""
    if document_type == "natural_person":
        return True
    if document_type == "legal_entity":
        return False
    digits = "".join(c for c in document_number or "" if c.isdigit())
    return not _COMPANY_NIT.fullmatch(digits)


def _masks(party) -> bool:
    return masks_party(party.document_type, party.document_number)


@register.filter
def party_display_name(name: str | None, party) -> str:
    """A party's name as the page may show it (`party` has `document_type`
    and `document_number`). A masked party's name keeps each word's first
    two letters and nothing more: «JUAN PÉREZ GÓMEZ» → «JU••• PÉ••• GÓ•••»
    (fixed-length mask, so word lengths don't leak either). Masked here,
    server-side, so the full name never reaches the browser."""
    if not name:
        return ""
    if not _masks(party):
        return name
    return " ".join(word[:NAME_VISIBLE] + NAME_MASK for word in name.split())


# Leading digits a natural person's amounts keep in clear.
AMOUNT_VISIBLE = 2


def mask_cop(amount: int, visible: int = AMOUNT_VISIBLE) -> str:
    """`cop` with only the first `visible` digits in clear, separators kept:
    "$ 36.161.788" -> "$ 36.•••.•••", "$ 3.332.332" -> "$ 3.3••.•••"."""
    shown = 0
    out = []
    for character in cop(amount):
        if character.isdigit():
            out.append(character if shown < visible else "•")
            shown += 1
        else:
            out.append(character)
    return "".join(out)


@register.filter
def cop_for(amount: int, masked: bool) -> str:
    """`cop`, or `mask_cop` on a natural person's page (`masked`)."""
    return mask_cop(amount) if masked else cop(amount)


@register.filter
def cop_for_party(amount: int, party) -> str:
    """`cop_for` keyed by the party (`masks_party`), for templates that have
    the party but no `mask_amounts` flag (the /resultados/ rows)."""
    return cop_for(amount, _masks(party))
