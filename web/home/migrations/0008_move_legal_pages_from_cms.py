from django.db import migrations

# CMS page slug → LegalDocument kind. The two legal texts used to be CMS pages.
SLUGS = {
    "terminos-y-condiciones": "terms",
    "politica-de-tratamiento-de-datos": "data_policy",
}
SEED_PLACEHOLDER = "BORRADOR — contenido pendiente."


def move(apps, schema_editor):
    Page = apps.get_model("cms", "Page")
    LegalDocument = apps.get_model("home", "LegalDocument")
    for slug, kind in SLUGS.items():
        page = Page.objects.filter(slug=slug).first()
        if page is None:
            continue
        published = page.status == "published"
        if not published and SEED_PLACEHOLDER not in page.body:
            # A draft with real text: moving it would publish it (a document is
            # public once it has content). Left in the CMS for an editor to copy.
            continue
        LegalDocument.objects.get_or_create(
            kind=kind,
            defaults={
                "title": page.title,
                "body": page.body if published else "",
                "meta_description": page.meta_description,
            },
        )
        page.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("home", "0007_legal_document"),
        ("cms", "0007_page_nav_placement"),
    ]
    operations = [migrations.RunPython(move, migrations.RunPython.noop)]
