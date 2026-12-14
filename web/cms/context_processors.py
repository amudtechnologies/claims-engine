from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .models import Article


def _has_live_articles() -> bool:
    return settings.CMS_ARTICLES_ENABLED and Article.objects.live().exists()


def articles(request):
    """`show_articles`: the articles section is on *and* has at least one
    live article. Gates base.html's nav «Recursos», the footer column of the
    same name and the 404's link, so none leads to an empty list. Lazy:
    pages that never ask don't pay for the query."""
    return {"show_articles": SimpleLazyObject(_has_live_articles)}
