from django.db import migrations


def drop_page_redirects(apps, schema_editor):
    """Redirects for retired page slugs: with no page route they lead nowhere.
    Article redirects (under /guias/) stay."""
    Redirect = apps.get_model("cms", "Redirect")
    Redirect.objects.exclude(old_path__startswith="/guias/").delete()


class Migration(migrations.Migration):
    """D42: the CMS has no pages. «Nosotros» and the legal texts live in home
    (D41, D38), whose data migrations read Page and must run first."""

    dependencies = [
        ("cms", "0007_page_nav_placement"),
        ("home", "0008_move_legal_pages_from_cms"),
        ("home", "0010_about_page_from_cms"),
    ]

    operations = [
        migrations.RunPython(drop_page_redirects, migrations.RunPython.noop),
        migrations.DeleteModel(name="Page"),
    ]
