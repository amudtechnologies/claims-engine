from urllib.parse import quote

from django.db import models


class CompanyProfile(models.Model):
    """Amud Technologies' own registration and contact details — the system's
    transactional data about itself, not pipeline output.
    """

    name = models.CharField(max_length=255)
    nit = models.CharField(max_length=32, verbose_name="NIT")
    phone = models.CharField(max_length=32)
    email = models.EmailField()
    address = models.CharField(max_length=255)
    description = models.TextField()

    class Meta:
        verbose_name = "company profile"
        verbose_name_plural = "company profile"

    def __str__(self) -> str:
        return self.name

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
