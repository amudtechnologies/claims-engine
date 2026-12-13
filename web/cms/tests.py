from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from home.models import CompanyProfile

from .models import Article, Category, Page, Redirect, Status
from .sanitize import sanitize_html


def make_page(slug="quienes-somos", **kwargs):
    kwargs.setdefault("title", slug.title())
    kwargs.setdefault("status", Status.PUBLISHED)
    return Page.objects.create(slug=slug, **kwargs)


def make_article(slug="guia", **kwargs):
    kwargs.setdefault("title", slug.title())
    kwargs.setdefault("status", Status.PUBLISHED)
    return Article.objects.create(slug=slug, **kwargs)


class SanitizeTests(TestCase):
    def test_strips_scripts_handlers_and_js_urls(self):
        dirty = (
            '<p onclick="x()">Hola</p><script>alert(1)</script>'
            '<a href="javascript:alert(1)">l</a><img src="data:text/html;base64,AA" onerror="x()">'
        )
        clean = sanitize_html(dirty)
        for bad in ("script", "onclick", "onerror", "javascript:", "data:"):
            self.assertNotIn(bad, clean)
        self.assertIn("Hola", clean)

    def test_keeps_editor_formatting_and_adds_rel(self):
        clean = sanitize_html('<h2>T</h2><table><tr><td>1</td></tr></table><a href="https://x.co">x</a>')
        self.assertIn("<h2>T</h2>", clean)
        self.assertIn("<table>", clean)
        self.assertIn("noopener", clean)

    def test_keeps_toolbar_output(self):
        html = (
            '<h2 style="text-align: center;">T</h2>'
            "<p><strike>a</strike><sup>2</sup><sub>1</sub></p>"
            '<hr><p style="color: red; text-align: right;">x</p>'
        )
        clean = sanitize_html(html)
        for kept in ("<strike>", "<sup>", "<sub>", "<hr>", "text-align:center", "text-align:right"):
            self.assertIn(kept, clean)
        self.assertNotIn("red", clean)

    def test_save_sanitizes_body(self):
        page = make_page(body="<p>ok</p><script>bad()</script>")
        page.refresh_from_db()
        self.assertNotIn("script", page.body)


class PageTests(TestCase):
    def test_published_page_is_served_and_draft_is_404(self):
        make_page("quienes-somos", body="<p>Quiénes somos</p>")
        make_page("borrador", status=Status.DRAFT)
        self.assertContains(self.client.get("/quienes-somos/"), "Quiénes somos")
        self.assertEqual(self.client.get("/borrador/").status_code, 404)

    def test_scheduled_page_is_not_public_yet(self):
        make_page("futuro", published_at=timezone.now() + timedelta(days=1))
        self.assertEqual(self.client.get("/futuro/").status_code, 404)

    def test_staff_can_preview_draft_with_noindex(self):
        User = get_user_model()
        staff = User.objects.create_superuser("admin", "a@x.co", "pw")
        make_page("borrador", status=Status.DRAFT)
        self.client.force_login(staff)
        response = self.client.get("/borrador/")
        self.assertContains(response, "noindex")

    def test_slug_unique_and_reserved(self):
        make_page("uno")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_page("uno")
        with self.assertRaises(ValidationError):
            Page(title="x", slug="radares").full_clean()

    def test_does_not_shadow_fixed_routes(self):
        self.assertEqual(self.client.get("/radares/").status_code, 301)
        self.assertEqual(self.client.get("/depositos-judiciales/").status_code, 200)

    def test_slug_change_creates_301_and_avoids_chains(self):
        page = make_page("viejo")
        page.slug = "medio"
        page.save()
        page.slug = "nuevo"
        page.save()
        for old in ("/viejo/", "/medio/"):
            response = self.client.get(old)
            self.assertRedirects(
                response, "/nuevo/", status_code=301, fetch_redirect_response=False
            )
        self.assertEqual(Redirect.objects.count(), 2)

    def test_unpublish_removes_page_footer_and_sitemap(self):
        page = make_page("legal", show_in_footer=True, footer_order=1)
        self.assertContains(self.client.get("/"), 'href="/legal/"')
        self.assertContains(self.client.get("/sitemap.xml"), "/legal/")
        page.status = Status.DRAFT
        page.save()
        self.assertNotContains(self.client.get("/"), 'href="/legal/"')
        self.assertNotContains(self.client.get("/sitemap.xml"), "/legal/")
        self.assertEqual(self.client.get("/legal/").status_code, 404)

    def test_deleted_page_is_404_and_gone_from_sitemap(self):
        page = make_page("temporal")
        page.delete()
        self.assertEqual(self.client.get("/temporal/").status_code, 404)
        self.assertNotContains(self.client.get("/sitemap.xml"), "/temporal/")


class FooterTests(TestCase):
    def test_footer_respects_flag_and_order(self):
        make_page("b-pagina", title="Segunda", show_in_footer=True, footer_order=20)
        make_page("a-pagina", title="Primera", show_in_footer=True, footer_order=10)
        make_page("oculta", title="Oculta", show_in_footer=False)
        make_page("borrador", title="Borrador", show_in_footer=True, status=Status.DRAFT)
        html = self.client.get("/").content.decode()
        legal = html[html.index('<nav class="footer-legal"'):html.index("</footer>")]
        self.assertLess(legal.index(">Primera<"), legal.index(">Segunda<"))
        self.assertNotIn(">Oculta<", legal)
        self.assertNotIn(">Borrador<", legal)

    def test_company_column_lists_live_footer_pages_marked_column(self):
        html = self.client.get("/").content.decode()
        self.assertNotIn(">Compañía</h2>", html)  # no such page yet: no column
        column_page = dict(show_in_footer=True, footer_column=True)
        make_page("quienes-somos", title="Nosotros", footer_order=20, **column_page)
        make_page("equipo", title="Equipo", footer_order=10, **column_page)
        make_page("aviso", title="Legal", show_in_footer=True)
        make_page("sin-footer", title="Fuera", footer_column=True)
        make_page("pendiente", title="Borrador", status=Status.DRAFT, **column_page)
        html = self.client.get("/").content.decode()
        start = html.index('<nav class="footer-col" aria-label="Compañía">')
        column = html[start:html.index("</nav>", start)]
        self.assertLess(column.index(">Equipo<"), column.index(">Nosotros<"))
        self.assertNotIn(">Legal<", column)
        self.assertNotIn(">Fuera<", html)  # «columna» alone doesn't put it in the footer
        self.assertNotIn(">Borrador<", column)
        self.assertIn(">Legal<", html[html.index('<nav class="footer-legal"'):])

    def test_resources_column_links_the_articles_section(self):
        html = self.client.get("/").content.decode()
        start = html.index('<nav class="footer-col" aria-label="Recursos">')
        column = html[start:html.index("</nav>", start)]
        self.assertIn('<a href="/guias/">Artículos</a>', column)
        with self.settings(CMS_ARTICLES_ENABLED=False):
            self.assertNotIn(">Recursos</h2>", self.client.get("/").content.decode())

    def test_no_company_menu_without_flagged_pages(self):
        self.assertNotContains(self.client.get("/"), ">Compañía <svg")

    def test_nav_lists_live_pages_flagged_for_the_menu(self):
        make_page("segunda", title="Segunda", show_in_nav=True, nav_order=20)
        make_page("primera", title="Primera", show_in_nav=True, nav_order=10)
        make_page("solo-footer", title="Solo footer", show_in_footer=True)
        make_page("borrador", title="Borrador", show_in_nav=True, status=Status.DRAFT)
        html = self.client.get("/primera/").content.decode()
        start = html.index('<nav class="nav-links"')
        nav = html[start:html.index("</nav>", start)]
        # A «Compañía» dropdown after «Soluciones», listing them in menu order.
        self.assertLess(nav.index(">Soluciones <"), nav.index(">Compañía <"))
        self.assertLess(nav.index(">Primera<"), nav.index(">Segunda<"))
        self.assertIn('href="/primera/" aria-current="page"', nav)
        # «Compañía» only opens the panel; it doesn't open a page itself.
        self.assertIn('<button type="button" class="nav-dd-trigger is-active"', nav)
        self.assertNotIn(">Solo footer<", nav)
        self.assertNotIn(">Borrador<", nav)

    def test_contact_column_lists_company_profile(self):
        CompanyProfile.objects.all().delete()
        CompanyProfile.objects.create(
            name="Amud", nit="1", phone="300 123 4567", email="a@b.co",
            address="Calle 1, Medellín", description="d",
        )
        html = self.client.get("/").content.decode()
        # The top nav's «Contacto» jumps down to this column (D37).
        nav = html[html.index('<header class="nav">'):html.index("</header>")]
        self.assertIn('<a href="#contacto">Contacto</a>', nav)
        footer = html[html.index('<footer class="footer">'):]
        self.assertIn('<div class="footer-col" id="contacto">', footer)
        self.assertIn('href="mailto:a@b.co"', footer)
        self.assertIn(
            'href="https://wa.me/573001234567?text=Hola%2C%20quiero%20conocer%20los%20servicios'
            '%20de%20Amud." target="_blank"',
            footer,
        )
        self.assertIn("<span>300 123 4567</span>", footer)
        self.assertIn("Calle 1, Medellín", footer)

    def test_no_contact_column_without_contact_data(self):
        CompanyProfile.objects.all().delete()
        response = self.client.get("/")
        self.assertNotContains(response, ">Contacto</h2>")
        self.assertNotContains(response, 'href="#contacto"')


class ArticleTests(TestCase):
    def setUp(self):
        # Migration 0003 seeds sample articles/categories; these tests need a clean slate.
        Article.objects.all().delete()
        Category.objects.all().delete()

    def test_detail_seo_metadata(self):
        article = make_article(
            "como-reclamar", meta_title="Cómo reclamar", meta_description="Desc SEO"
        )
        article.categories.add(Category.objects.create(name="Guías", slug="guias-cat"))
        response = self.client.get("/guias/como-reclamar/")
        self.assertContains(response, "<title>Cómo reclamar — Amud Technologies</title>", html=True)
        self.assertContains(response, 'name="description" content="Desc SEO"')
        self.assertContains(response, 'rel="canonical" href="http://testserver/guias/como-reclamar/"')
        self.assertContains(response, 'property="og:type" content="article"')
        self.assertContains(response, '"@type": "Article"')
        self.assertContains(response, "BreadcrumbList")

    def test_json_ld_cannot_be_broken_out_of(self):
        make_article("xss", title="</script><script>alert(1)</script>")
        self.assertNotContains(self.client.get("/guias/xss/"), "</script><script>alert(1)")

    def test_author_display_never_leaks_username(self):
        user = get_user_model().objects.create_user("secret_login", password="pw")
        article = make_article("a", author=user)
        self.assertEqual(article.author_display, "Equipo Amud Technologies")
        self.assertNotContains(self.client.get("/guias/a/"), "secret_login")

    def test_list_updates_automatically_and_hides_drafts(self):
        self.assertNotContains(self.client.get("/guias/"), "Nueva guía")
        make_article("nueva", title="Nueva guía")
        make_article("oculta", title="Guía oculta", status=Status.DRAFT)
        response = self.client.get("/guias/")
        self.assertContains(response, "Nueva guía")
        self.assertNotContains(response, "Guía oculta")
        self.assertEqual(self.client.get("/guias/oculta/").status_code, 404)

    def test_category_page_paginates(self):
        cat = Category.objects.create(name="Guías", slug="guias-cat")
        for i in range(11):
            make_article(f"art-{i}", title=f"Art {i}").categories.add(cat)
        self.assertEqual(len(self.client.get("/guias/categoria/guias-cat/").context["page_obj"]), 9)
        page2 = self.client.get("/guias/categoria/guias-cat/?page=2")
        self.assertEqual(len(page2.context["page_obj"]), 2)
        self.assertContains(
            page2, 'rel="canonical" href="http://testserver/guias/categoria/guias-cat/?page=2"'
        )

    def test_list_groups_by_category_with_chips_and_clipped_summary(self):
        legal = Category.objects.create(name="Legal", slug="legal")
        deposits = Category.objects.create(name="Depósitos", slug="depositos")
        long_body = "<p>" + "x" * 40 + "</p><p>" + "y" * 40 + "</p>"
        make_article("a1", title="Primera", body=long_body).categories.add(legal, deposits)
        make_article("a2", title="Segunda").categories.add(legal)
        make_article("a3", title="Sin categoría")
        response = self.client.get("/guias/")
        groups = response.context["groups"]
        # Each article appears once, under its first category (alphabetical).
        self.assertEqual([g["category"] for g in groups], [deposits, legal, None])
        self.assertContains(response, 'href="/guias/categoria/legal/"')  # chip links
        # The card shows the body as text: tags gone, blocks kept apart.
        self.assertContains(response, "x" * 40 + " " + "y" * 9 + "...")
        self.assertNotContains(response, "y" * 10)

    def test_meta_description_falls_back_to_body_text(self):
        make_article("sin-meta", body="<h2>Plazo</h2><p>Veinte días &amp; hábiles.</p>")
        response = self.client.get("/guias/sin-meta/")
        self.assertContains(response, 'content="Plazo Veinte días &amp; hábiles."')

    def test_placeholder_image_when_no_featured_image(self):
        make_article("sin-imagen")
        self.assertContains(self.client.get("/guias/"), "img/article-placeholder.svg")

    def test_group_preview_limited_with_link_to_category(self):
        cat = Category.objects.create(name="Legal", slug="legal")
        for i in range(8):
            make_article(f"g-{i}").categories.add(cat)
        response = self.client.get("/guias/")
        self.assertEqual(len(response.context["groups"][0]["articles"]), 6)
        self.assertContains(response, "Ver las 8 guías")

    def test_nav_resources_opens_the_articles(self):
        """The articles are under «Recursos», in the footer (D36) and the
        top nav (D37)."""
        html = self.client.get("/").content.decode()
        nav = html[html.index('<header class="nav">'):html.index("</header>")]
        # D37: «Recursos», after «Soluciones», opens the articles.
        self.assertIn('<a href="/guias/">Recursos</a>', nav)
        self.assertLess(nav.index(">Soluciones <"), nav.index(">Recursos<"))
        with self.settings(CMS_ARTICLES_ENABLED=False):
            self.assertNotContains(self.client.get("/"), ">Recursos</a>")

    def test_empty_list_is_noindex_and_not_in_sitemap(self):
        self.assertContains(self.client.get("/guias/"), "noindex")
        self.assertNotContains(self.client.get("/sitemap.xml"), "/guias/</loc>")
        make_article("uno")
        self.assertNotContains(self.client.get("/guias/"), "noindex")

    def test_category_filter_and_inactive_category(self):
        cat = Category.objects.create(name="Prescripción", slug="prescripcion")
        make_article("en-cat", title="En categoría").categories.add(cat)
        make_article("fuera", title="Fuera de categoría")
        response = self.client.get("/guias/categoria/prescripcion/")
        self.assertContains(response, "En categoría")
        self.assertNotContains(response, "Fuera de categoría")
        cat.is_active = False
        cat.save()
        self.assertEqual(self.client.get("/guias/categoria/prescripcion/").status_code, 404)

    def test_article_slug_change_redirects(self):
        article = make_article("antes")
        article.slug = "despues"
        article.save()
        self.assertRedirects(
            self.client.get("/guias/antes/"), "/guias/despues/", status_code=301,
            fetch_redirect_response=False,
        )

    def test_sitemap_lists_only_live_content(self):
        make_article("publicado")
        make_article("borrador", status=Status.DRAFT)
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/guias/publicado/", xml)
        self.assertNotIn("/guias/borrador/", xml)

    def test_published_at_set_on_first_publish(self):
        article = make_article("auto")
        self.assertIsNotNone(article.published_at)


class AdminPermissionTests(TestCase):
    def test_editor_without_publish_perm_cannot_publish(self):
        from django.contrib.auth.models import Permission

        User = get_user_model()
        editor = User.objects.create_user("ed", password="pw", is_staff=True)
        codenames = ["add_page", "change_page", "view_page"]
        editor.user_permissions.set(Permission.objects.filter(codename__in=codenames))
        self.client.force_login(editor)
        response = self.client.get(reverse("admin:cms_page_add"))
        self.assertEqual(response.status_code, 200)
        form_fields = response.context["adminform"].form.fields
        self.assertNotIn("status", form_fields)

    def test_publisher_sees_status(self):
        admin_user = get_user_model().objects.create_superuser("root", "r@x.co", "pw")
        self.client.force_login(admin_user)
        response = self.client.get(reverse("admin:cms_page_add"))
        self.assertIn("status", response.context["adminform"].form.fields)
        self.assertEqual(self.client.get(reverse("admin:cms_article_add")).status_code, 200)


class RobotsTests(TestCase):
    def test_robots_blocks_real_admin_path(self):
        body = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /management/", body)
        self.assertIn("Sitemap:", body)

    def test_per_query_pages_are_crawlable_but_never_indexed(self):
        # Crawlable, so the noindex is read; a robots.txt block would hide it.
        body = self.client.get("/robots.txt").content.decode()
        self.assertNotIn("Disallow: /resultados/", body)
        self.assertNotIn("Disallow: /depositos-judiciales/resultado/", body)
        # Every response on those paths says noindex, redirects included;
        # the radar's page is declared by the radar (private_url_names).
        for url in ("/resultados/", "/depositos-judiciales/resultado/"):
            response = self.client.get(url)
            self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow, noarchive", url)
        # Public pages carry no such header.
        self.assertNotIn("X-Robots-Tag", self.client.get("/robots.txt"))


class SummaryTests(TestCase):
    def test_summary_reads_paragraphs_not_headings(self):
        from cms.views import _summary

        body = "<h2>Capítulo I</h2><h3>Cláusula 1</h3><p>El sitio web es de Amud.</p>"
        self.assertEqual(_summary(body), "El sitio web es de Amud.")
        self.assertEqual(_summary("Texto sin párrafos"), "Texto sin párrafos")

    def test_summary_skips_tables(self):
        from cms.views import _summary

        body = (
            "<h1>Política</h1><table><tr><td><p>Razón social</p></td><td><p>[NIT]</p></td></tr>"
            "</table><p>Esta política regula el tratamiento de datos.</p>"
        )
        self.assertEqual(_summary(body), "Esta política regula el tratamiento de datos.")


class SeoLinkingTests(TestCase):
    def setUp(self):
        Article.objects.all().delete()
        Category.objects.all().delete()

    def test_page_description_falls_back_to_body(self):
        make_page("metodologia", body="<p>Cómo procesamos <strong>fuentes oficiales</strong>.</p>")
        response = self.client.get("/metodologia/")
        self.assertContains(
            response, 'name="description" content="Cómo procesamos fuentes oficiales."'
        )

    def test_article_in_radar_category_links_to_radar_landing(self):
        cat = Category.objects.create(name="Depósitos judiciales", slug="depositos-judiciales")
        make_article("que-es").categories.add(cat)
        response = self.client.get("/guias/que-es/")
        self.assertContains(response, "Radar relacionado")
        self.assertContains(response, 'href="/depositos-judiciales/" class="btn-link"')
        self.assertContains(response, "Siga leyendo", count=0)  # no related articles here
        self.assertContains(response, "#organization")

    def test_radar_landing_lists_guides_of_its_category(self):
        cat = Category.objects.create(name="Depósitos judiciales", slug="depositos-judiciales")
        make_article("como-reclamar", title="Cómo reclamar").categories.add(cat)
        make_article("borrador", status=Status.DRAFT).categories.add(cat)
        response = self.client.get("/depositos-judiciales/")
        self.assertContains(response, "Guías relacionadas")
        self.assertContains(response, 'href="/guias/como-reclamar/"')
        self.assertNotContains(response, 'href="/guias/borrador/"')

    def test_radar_landing_without_guides_has_no_section(self):
        self.assertNotContains(self.client.get("/depositos-judiciales/"), "Guías relacionadas")


class NotFoundTests(TestCase):
    def test_404_is_branded_and_noindex(self):
        response = self.client.get("/no-existe-esta-pagina/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "No encontramos esta página", status_code=404)
        self.assertContains(response, "noindex", status_code=404)
        self.assertContains(response, 'action="/resultados/"', status_code=404)


class LegalSlugTests(TestCase):
    def test_legal_document_slugs_are_reserved(self):
        for slug in ("terminos-y-condiciones", "politica-de-tratamiento-de-datos"):
            with self.assertRaises(ValidationError):
                Page(title="x", slug=slug).full_clean()
