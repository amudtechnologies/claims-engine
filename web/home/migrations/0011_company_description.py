from django.db import migrations

OLD = "Monitoreamos fuentes oficiales para encontrar dinero y activos que podrían ser suyos."
NEW = "Identificamos recursos y activos que pasan inadvertidos."


def update_description(apps, schema_editor):
    """D56: the footer's line. Only the previous text is replaced: one edited
    in the admin since then stays."""
    CompanyProfile = apps.get_model("home", "CompanyProfile")
    for profile in CompanyProfile.objects.all():
        if profile.description.strip() == OLD:
            profile.description = NEW
            profile.save(update_fields=["description"])


class Migration(migrations.Migration):
    dependencies = [("home", "0010_about_page_from_cms")]
    operations = [migrations.RunPython(update_description, migrations.RunPython.noop)]
