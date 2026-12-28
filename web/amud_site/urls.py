"""URL configuration for amud_site project."""

from cms import views as cms_views
from cms.sitemaps import sitemaps
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django_summernote.views import SummernoteEditor, SummernoteUploadAttachment
from home import views as home_views

urlpatterns = [
    path("management/admin/", admin.site.urls),
    # django_summernote.urls, spelled out to require staff: the package leaves
    # both the editor and the upload open to anyone.
    path(
        "management/summernote/editor/<id>/",
        staff_member_required(SummernoteEditor.as_view()),
        name="django_summernote-editor",
    ),
    path(
        "management/summernote/upload_attachment/",
        staff_member_required(SummernoteUploadAttachment.as_view()),
        name="django_summernote-upload_attachment",
    ),
    path("robots.txt", home_views.robots_txt, name="robots_txt"),
    path(".well-known/security.txt", home_views.security_txt, name="security_txt"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap_xml"),
    path("", include("home.urls")),
    path("depositos-judiciales/", include("judicial_deposits.urls")),
    path("", include("cms.urls")),
]

if settings.MEDIA_S3_BUCKET:
    urlpatterns.insert(0, path("media/<path:path>", cms_views.media, name="media"))
elif settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
