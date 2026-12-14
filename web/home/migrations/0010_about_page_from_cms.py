from django.db import migrations


def remove_cms_about_page(apps, schema_editor):
    """D41: «Nosotros» is served by home (home/about.html), its copy moved
    into the template. The CMS page at the same slug would only duplicate it
    in the footer and nav, so it goes (with any redirect pointing at it)."""
    Page = apps.get_model("cms", "Page")
    Redirect = apps.get_model("cms", "Redirect")
    Page.objects.filter(slug="nosotros").delete()
    Redirect.objects.filter(old_path="/nosotros/").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("home", "0009_search_rate_entry"),
        ("cms", "0007_page_nav_placement"),
    ]
    operations = [migrations.RunPython(remove_cms_about_page, migrations.RunPython.noop)]
