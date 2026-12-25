from django.urls import path

from . import views

app_name = "home"

urlpatterns = [
    path("", views.index, name="index"),
    path("radares/", views.radares, name="radares"),
    path("resultados/", views.results, name="results"),
    path("nosotros/", views.about, name="about"),
    path("contacto/", views.contact, name="contact"),
    # The legal documents (LegalDocument), at the paths they had as CMS pages.
    path(
        "terminos-y-condiciones/",
        views.legal_document,
        {"slug": "terminos-y-condiciones"},
        name="terms",
    ),
    path(
        "politica-de-tratamiento-de-datos/",
        views.legal_document,
        {"slug": "politica-de-tratamiento-de-datos"},
        name="data_policy",
    ),
]
