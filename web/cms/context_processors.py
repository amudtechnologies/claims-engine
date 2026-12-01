from django.conf import settings

from .models import Page


def _live_pages(in_column: bool):
    return list(
        Page.objects.live()
        .filter(show_in_footer=True, footer_column=in_column)
        .order_by("footer_order", "title")
        .only("title", "slug")
    )


def _nav_pages():
    return list(
        Page.objects.live()
        .filter(show_in_nav=True)
        .order_by("nav_order", "title")
        .only("title", "slug")
    )


def footer_pages(request):
    """Live pages flagged for the footer, in admin-configured order (D36):
    those marked «columna» in the «Compañía» column (`company_pages`), the
    rest in the bottom bar (`footer_pages`); and, separately, those flagged
    «mostrar en el menú» for the top nav (`nav_pages`). Fetched lazily so pages that never
    render the footer don't pay for the queries."""
    from django.utils.functional import SimpleLazyObject

    return {
        "nav_pages": SimpleLazyObject(_nav_pages),
        "company_pages": SimpleLazyObject(lambda: _live_pages(in_column=True)),
        "articles_enabled": settings.CMS_ARTICLES_ENABLED,
        "footer_pages": SimpleLazyObject(lambda: _live_pages(in_column=False)),
    }
