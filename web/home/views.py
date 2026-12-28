
from datetime import timedelta

from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from . import radars
from .contact import contact_url, read_message
from .models import LegalDocument
from .ratelimit import limit_searches


def robots_txt(request):
    """Only the admin is disallowed. The per-query pages (/resultados/ and
    each radar's own) stay crawlable on purpose so search engines can read
    their noindex — see home/middleware.py and docs/seo-strategy.md («Páginas por consulta»). The
    sitemap itself is django.contrib.sitemaps (cms/sitemaps.py), wired in
    urls.py."""
    lines = [
        "User-agent: *",
        "Disallow: /management/",
        "",
        f"Sitemap: {request.scheme}://{request.get_host()}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def security_txt(request):
    """RFC 9116: where to report a vulnerability. `Expires` is required and
    must stay under a year away."""
    site = f"{request.scheme}://{request.get_host()}"
    expires = (timezone.now() + timedelta(days=180)).strftime("%Y-%m-%dT00:00:00Z")
    lines = [
        f"Contact: {site}{reverse('home:contact')}",
        f"Expires: {expires}",
        "Preferred-Languages: es, en",
        f"Canonical: {site}/.well-known/security.txt",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


def index(request):
    context = {
        "active_nav": "home",
        # The home page carries the company concept (money, claims and assets
        # found in public data); each radar landing owns its own product
        # queries, so the two don't compete for the same terms.
        # Brand + category: «a su nombre» / «sin reclamar» promised what a
        # finding cannot confirm, and the product terms belong to each radar.
        "page_title": "Amud Technologies - Consulta de derechos económicos por NIT o cédula",
        "page_description": (
            "Consulte gratis y sin registro, con un NIT o una cédula, si existen "
            "derechos económicos a su favor. Amud Technologies es una empresa "
            "privada e independiente."
        ),
    }
    # D45: the home is the search alone; the radars are on «Nosotros».
    return render(request, "home/index.html", context)


def _active_radar_cards():
    """One card per active radar, with its figures — no "En desarrollo"
    placeholders. Shown in «Nosotros»'s «Nuestras soluciones» (D45)."""
    return [
        (spec, spec.card_stats() if spec.card_stats else [])
        for spec in radars.all_radars()
        if spec.is_active
    ]


def radares(request):
    """The radar index used to be its own page; it is now «Nosotros»'s
    «Nuestras soluciones» (D45). Kept as a permanent redirect for old links."""
    return redirect(reverse("home:about") + "#soluciones", permanent=True)


@limit_searches
def results(request):
    raw_document_number = request.GET.get("nit", "").strip()
    if not raw_document_number:
        return redirect("home:index")

    normalized_document_number = "".join(c for c in raw_document_number if c.isdigit())
    context = {
        # A per-query page, not a nav destination: no nav item is active here.
        "active_nav": None,
        "page_title": "Resultados de su consulta - Amud Technologies",
        "page_description": (
            "Resultados de la búsqueda por número de identificación en los "
            "radares activos de Amud Technologies."
        ),
        "raw_document_number": raw_document_number,
        "normalized_document_number": normalized_document_number,
        "searched_at": timezone.localdate(),
        # Below this many digits the input isn't a NIT or cédula-shaped number
        # at all — worth telling the user to check what they typed, distinct
        # from a well-formed document number that genuinely has no match in
        # the radars processed so far.
        "document_number_looks_invalid": len(normalized_document_number) < 5,
    }

    available = [r for r in radars.all_radars() if r.is_active and r.is_available()]
    context["available_radars"] = available
    if not available:
        context["cache_unavailable"] = True
        return render(request, "home/results.html", context)

    if not context["document_number_looks_invalid"]:
        matches = []
        for spec in available:
            match = spec.search(raw_document_number)
            if match:
                matches.append((spec, match))
        context["matches"] = matches
        if not matches:
            context["contact_url"] = contact_url(normalized_document_number)
        if matches:
            # Identity (name, document type, RUES status) is core/party data,
            # the same whichever radar reports it.
            context["identity"] = matches[0][1]

    return render(request, "home/results.html", context)


def about(request):
    """«Nosotros»: the company page. Its copy and layout live in the template,
    like the home's, not in the CMS — the editor's sanitizer strips the
    classes a designed page needs."""
    return render(
        request,
        "home/about.html",
        {
            "active_nav": "about",
            "radars": _active_radar_cards(),
            "page_title": "Inteligencia sobre derechos económicos - Amud Technologies",
            "page_description": (
                "Empresa privada e independiente que monitorea, identifica y analiza "
                "derechos económicos dispersos en registros, publicaciones y procesos, "
                "y facilita que se hagan efectivos."
            ),
        },
    )


def contact(request):
    """The contact page (D46): email and WhatsApp, read from CompanyProfile
    (home/context_processors.py). No form, nothing stored. Coming from a
    consulted number (home/contact.py), both open with the message written."""
    number, message = read_message(request.GET)
    response = render(
        request,
        "home/contact.html",
        {
            "contact_number": number,
            "contact_message": message,
            "contact_subject": f"Consulta del número {number}",
            "active_nav": "contact",
            "page_title": "Contacto - Amud Technologies",
            "page_description": (
                "Escriba a Amud Technologies por correo electrónico o por WhatsApp "
                "sobre su consulta, la recuperación de derechos económicos o el "
                "monitoreo de procesos judiciales."
            ),
        },
    )
    if number:
        # Carries a document number, like the per-query pages.
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        response["Cache-Control"] = "private, no-store"
    return response


def legal_document(request, slug):
    """Terms and conditions or the data policy (LegalDocument). A document
    without content is a 404, as a draft CMS page used to be."""
    from cms.views import _summary

    kind = next(k for k, s in LegalDocument.SLUGS.items() if s == slug)
    document = LegalDocument.objects.filter(kind=kind).first()
    if document is None or not document.has_content:
        raise Http404
    return render(
        request,
        "home/legal_document.html",
        {
            "document": document,
            "page_title": f"{document.display_title} - Amud Technologies",
            "page_description": document.meta_description or _summary(document.body),
            "crumbs": [("Inicio", reverse("home:index")), (document.display_title, None)],
        },
    )
