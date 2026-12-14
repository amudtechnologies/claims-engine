from django.conf import settings
from django.urls import path

from . import views

app_name = "cms"

urlpatterns = []
if settings.CMS_ARTICLES_ENABLED:
    urlpatterns += [
        path("guias/", views.article_list, name="article_list"),
        path("guias/categoria/<slug:category_slug>/", views.article_list, name="category"),
        path("guias/<slug:slug>/", views.article_detail, name="article_detail"),
    ]
