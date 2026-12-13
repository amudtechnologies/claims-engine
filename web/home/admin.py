from django.contrib import admin
from django_summernote.widgets import SummernoteWidget

from .models import CompanyProfile, LegalDocument


@admin.register(CompanyProfile)
class CompanyProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "nit", "phone", "email")


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = ("__str__", "kind", "updated_at")
    readonly_fields = ("updated_at",)
    fields = ("kind", "title", "body", "meta_description", "updated_at")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "body":
            kwargs["widget"] = SummernoteWidget
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def has_add_permission(self, request):
        # One row per kind: nothing left to add once both exist.
        return (
            super().has_add_permission(request)
            and LegalDocument.objects.count() < len(LegalDocument.Kind)
        )

    def view_on_site(self, obj):
        return obj.get_absolute_url()
