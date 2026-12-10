import mimetypes
import posixpath
import re

from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.text import Truncator
from home import radars

from .models import Article, Category, Page, Redirect

ARTICLES_PER_PAGE = 9


def _summary(html: str, limit: int = 155) -> str:
    """Plain-text opening of an HTML body, for a meta description the editor
    left blank — so pages don't all fall back to the same site-wide text.
    Read from the body's paragraphs, not its headings: a legal page opening
    with «Capítulo I…» / «Cláusula 1…» headings otherwise ran them together
    («…generalesCláusula 1…») into the snippet. Tables are skipped too: a
    legal page opening with its identification table («Dato · Información ·
    Razón social…») otherwise became the snippet."""
    prose = re.sub(r"<table[\s>].*?</table>", " ", html, flags=re.S | re.I)
    paragraphs = re.findall(r"<p[\s>].*?</p>", prose, flags=re.S | re.I)
    source = " ".join(paragraphs) if paragraphs else prose
    text = " ".join(strip_tags(source).split())
    return Truncator(text).chars(limit)


def _can_preview(request, model) -> bool:
    opts = model._meta
    perm = f"{opts.app_label}.change_{opts.model_name}"
    return request.user.is_staff and request.user.has_perm(perm)


def _get_live_or_redirect(request, model, slug):
    """Live row for `slug`; a staff user with change permission may also see
    drafts (marked noindex in the template). Otherwise a retired slug 301s to
    its replacement, and anything else — draft, unpublished, deleted — is a 404."""
    try:
        obj = model.objects.get(slug=slug)
    except model.DoesNotExist:
        obj = None
    if obj is not None and (obj.is_live or _can_preview(request, model)):
        return obj, None
    if obj is None:
        redirect = Redirect.objects.filter(old_path=request.path).first()
        if redirect:
            return None, HttpResponsePermanentRedirect(redirect.new_path)
    raise Http404


def page_detail(request, slug):
    page, redirect = _get_live_or_redirect(request, Page, slug)
    if redirect:
        return redirect
    return render(
        request,
        "cms/page_detail.html",
        {
            "page": page,
            "page_title": f"{page.seo_title} — Amud Technologies",
            "page_description": page.meta_description or _summary(page.body),
            "crumbs": [("Inicio", reverse("home:index")), (page.title, None)],
            "is_preview": not page.is_live,
        },
    )


def article_detail(request, slug):
    article, redirect = _get_live_or_redirect(request, Article, slug)
    if redirect:
        return redirect
    categories = [c for c in article.categories.all() if c.is_active]
    related = (
        Article.objects.live()
        .filter(categories__in=categories)
        .exclude(pk=article.pk)
        .distinct()[:3]
        if categories
        else []
    )
    # A category named after a radar (same slug) ties the guide to that
    # radar's landing, so informational reading leads to the product.
    category_slugs = {c.slug for c in categories}
    related_radars = [
        r for r in radars.all_radars() if r.is_active and r.slug in category_slugs
    ]
    canonical_url = request.build_absolute_uri(article.get_absolute_url())
    description = article.meta_description or article.body_text[:160].rstrip()
    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": article.seo_title,
        "description": description,
        "mainEntityOfPage": canonical_url,
        "author": {"@type": "Organization" if not article.author else "Person",
                   "name": article.author_display},
        "publisher": {
            "@type": "Organization",
            "@id": request.build_absolute_uri("/") + "#organization",
            "name": "Amud Technologies",
        },
        "datePublished": article.published_at.isoformat() if article.published_at else None,
        "dateModified": article.updated_at.isoformat(),
    }
    if article.featured_image:
        article_ld["image"] = request.build_absolute_uri(article.featured_image.url)
    return render(
        request,
        "cms/article_detail.html",
        {
            "article": article,
            "categories": categories,
            "related_articles": related,
            "related_radars": related_radars,
            # Shown only when the article changed after the day it was published.
            "was_updated": bool(
                article.published_at
                and article.updated_at.date() > article.published_at.date()
            ),
            "canonical_url": canonical_url,
            "article_ld": article_ld,
            "crumbs": [
                ("Inicio", reverse("home:index")),
                ("Artículos", reverse("cms:article_list")),
                (article.title, None),
            ],
            "active_nav": "articles",
            "page_title": f"{article.seo_title} — Amud Technologies",
            "page_description": description,
            "is_preview": not article.is_live,
        },
    )


GROUP_PREVIEW_SIZE = 6


def _group_by_first_category(articles):
    """[(category_or_None, [articles])]: each article sits under its first
    active category (alphabetical), so no article is repeated on the page;
    uncategorized ones go last."""
    groups, uncategorized = {}, []
    for article in articles:
        active = sorted((c for c in article.categories.all() if c.is_active), key=lambda c: c.name)
        if active:
            groups.setdefault(active[0], []).append(article)
        else:
            uncategorized.append(article)
    ordered = sorted(groups.items(), key=lambda item: item[0].name)
    if uncategorized:
        ordered.append((None, uncategorized))
    return ordered


def article_list(request, category_slug=None):
    articles = Article.objects.live().select_related("author").prefetch_related("categories")
    category = None
    page_obj = None
    groups = []
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug, is_active=True)
        page_obj = Paginator(articles.filter(categories=category), ARTICLES_PER_PAGE).get_page(
            request.GET.get("page")
        )
        shown = list(page_obj)
    else:
        for group_category, items in _group_by_first_category(articles):
            groups.append(
                {
                    "category": group_category,
                    "articles": items[:GROUP_PREVIEW_SIZE],
                    "total": len(items),
                }
            )
        shown = [a for g in groups for a in g["articles"]]

    if category:
        title = category.meta_title or f"{category.name}: guías y explicaciones"
        description = category.meta_description or category.description
    else:
        title = "Artículos sobre dinero, activos y depósitos judiciales"
        description = (
            "Explicaciones claras sobre acreencias, dinero sin reclamar, depósitos "
            "judiciales y derechos económicos en Colombia: qué son, cómo funcionan "
            "y qué puede hacer."
        )
    crumbs = [("Inicio", reverse("home:index"))]
    if category:
        crumbs += [("Artículos", reverse("cms:article_list")), (category.name, None)]
    else:
        crumbs.append(("Artículos", None))
    list_ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": description,
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": i,
                    "url": request.build_absolute_uri(a.get_absolute_url()),
                    "name": a.seo_title,
                }
                for i, a in enumerate(shown, start=1)
            ],
        },
    }
    return render(
        request,
        "cms/article_list.html",
        {
            "crumbs": crumbs,
            "page_obj": page_obj,
            "groups": groups,
            "has_articles": bool(shown),
            "category": category,
            "categories": Category.objects.filter(
                is_active=True, pk__in=Article.objects.live().values("categories")
            ),
            "list_ld": list_ld,
            "active_nav": "articles",
            "page_title": f"{title} — Amud Technologies",
            "page_description": description,
        },
    )


MEDIA_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def media(request, path):
    """Serves uploaded images from the (private) media bucket. Images only,
    and only normalized relative paths."""
    clean = posixpath.normpath(path)
    extension = posixpath.splitext(clean)[1].lower()
    if clean.startswith(("..", "/")) or extension not in MEDIA_EXTENSIONS:
        raise Http404
    try:
        file = default_storage.open(clean, "rb")
    except OSError:
        raise Http404 from None
    content_type = mimetypes.guess_type(clean)[0] or "application/octet-stream"
    response = FileResponse(file, content_type=content_type)
    response["Cache-Control"] = "public, max-age=86400"
    return response
