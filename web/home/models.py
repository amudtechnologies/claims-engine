import re
from urllib.parse import quote

from django.db import models


class CompanyProfile(models.Model):
    """Amud Technologies' own registration and contact details — the system's
    transactional data about itself, not pipeline output.
    """

    # Every field is optional: the templates show each one only when filled.
    name = models.CharField(max_length=255, blank=True)
    nit = models.CharField(max_length=32, blank=True, verbose_name="NIT")
    phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "company profile"
        verbose_name_plural = "company profile"

    def __str__(self) -> str:
        return self.name or "Company profile"

    @property
    def whatsapp_url(self) -> str:
        """wa.me link to `phone` (D36: the footer's contact). A 10-digit
        Colombian number gets the 57 country code; anything else is used as
        typed, digits only."""
        digits = "".join(ch for ch in self.phone if ch.isdigit())
        if not digits:
            return ""
        if len(digits) == 10:
            digits = "57" + digits
        message = quote("Hola, quiero conocer los servicios de Amud.")
        return f"https://wa.me/{digits}?text={message}"


class LegalDocument(models.Model):
    """The site's two legal texts — terms and conditions, and the personal
    data policy — kept beside CompanyProfile as the company's own documents
    rather than as CMS pages. One row per `kind`, served at a fixed URL; a
    document is public (page, footer, sitemap) only once its body is filled."""

    class Kind(models.TextChoices):
        TERMS = "terms", "Términos y condiciones"
        DATA_POLICY = "data_policy", "Política de tratamiento de datos"

    # Fixed public paths, kept from when these were CMS pages so links survive.
    SLUGS = {
        Kind.TERMS: "terminos-y-condiciones",
        Kind.DATA_POLICY: "politica-de-tratamiento-de-datos",
    }

    kind = models.CharField("documento", max_length=16, choices=Kind.choices, unique=True)
    title = models.CharField(
        "título", max_length=200, blank=True, help_text="Vacío: el nombre del documento."
    )
    body = models.TextField("contenido", blank=True)
    meta_description = models.CharField(max_length=160, blank=True)
    updated_at = models.DateTimeField("última actualización", auto_now=True)

    class Meta:
        ordering = ["kind"]
        verbose_name = "documento legal"
        verbose_name_plural = "documentos legales"

    def __str__(self) -> str:
        return self.display_title

    @property
    def display_title(self) -> str:
        return self.title or self.get_kind_display()

    @property
    def slug(self) -> str:
        return self.SLUGS[self.kind]

    def get_absolute_url(self) -> str:
        return f"/{self.slug}/"

    @property
    def has_content(self) -> bool:
        """Text, not just markup: an editor's leftover «<p><br></p>» is empty."""
        return bool(re.sub(r"<[^>]+>|&nbsp;|\s", "", self.body or ""))

    @classmethod
    def published(cls):
        """Documents with content, terms first: what the footer and sitemap list."""
        docs = [d for d in cls.objects.exclude(body="") if d.has_content]
        order = list(cls.Kind)
        return sorted(docs, key=lambda d: order.index(d.kind))

    def save(self, *args, **kwargs):
        from cms.sanitize import sanitize_html

        self.body = sanitize_html(self.body)
        super().save(*args, **kwargs)


class SearchRateEntry(models.Model):
    """One document number searched by one client (home/ratelimit.py): the
    search rate limit counts these rows. Both values are HMACs, never the
    address or the number in clear, and rows are deleted once older than
    the longest limit window (a day)."""

    client = models.CharField(max_length=32)
    document = models.CharField(max_length=32)
    created_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(fields=["client", "created_at"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.client[:8]} {self.created_at:%Y-%m-%d %H:%M}"
