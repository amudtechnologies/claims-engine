
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from home.models import CompanyProfile

from .models import Article, Category, Status
from .sanitize import sanitize_html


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
        article = make_article(body="<p>ok</p><script>bad()</script>")
        article.refresh_from_db()
        self.assertNotIn("script", article.body)


class NoPagesTests(TestCase):
    """D42: the CMS has no pages any more: no catch-all /<slug>/ route."""

    def test_unknown_slug_is_404(self):
        self.assertEqual(self.client.get("/quienes-somos/").status_code, 404)

    def test_fixed_routes_still_served(self):
        self.assertEqual(self.client.get("/radares/").status_code, 301)
        self.assertEqual(self.client.get("/depositos-judiciales/").status_code, 200)
        self.assertEqual(self.client.get("/nosotros/").status_code, 200)


class FooterTests(TestCase):
    def test_resources_column_links_the_articles_section(self):
        # Only with a live article: none, or only drafts, means no column.
        self.assertNotContains(self.client.get("/"), ">Recursos</h2>")
        make_article("borrador", status=Status.DRAFT)
        self.assertNotContains(self.client.get("/"), ">Recursos</h2>")
        make_article("guia")
        html = self.client.get("/").content.decode()
        start = html.index('<nav class="footer-col" aria-label="Recursos">')
        column = html[start:html.index("</nav>", start)]
        self.assertIn('<a href="/guias/">Artículos</a>', column)
        with self.settings(CMS_ARTICLES_ENABLED=False):
            self.assertNotIn(">Recursos</h2>", self.client.get("/").content.decode())

    def test_company_menu_and_column_list_about(self):
        html = self.client.get("/nosotros/").content.decode()
        start = html.index('<nav class="nav-links"')
        nav = html[start:html.index("</nav>", start)]
        self.assertLess(nav.index(">Soluciones <"), nav.index(">Compañía <"))
        self.assertIn('href="/nosotros/" aria-current="page"', nav)
        self.assertIn('<button type="button" class="nav-dd-trigger is-active"', nav)
        start = html.index('<nav class="footer-col" aria-label="Compañía">')
        column = html[start:html.index("</nav>", start)]
        self.assertIn('<li><a href="/nosotros/">Nosotros</a></li>', column)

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
        top nav (D37), only while there is a live article."""
        self.assertNotContains(self.client.get("/"), ">Recursos</a>")
        make_article("guia")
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
        codenames = ["add_article", "change_article", "view_article"]
        editor.user_permissions.set(Permission.objects.filter(codename__in=codenames))
        self.client.force_login(editor)
        response = self.client.get(reverse("admin:cms_article_add"))
        self.assertEqual(response.status_code, 200)
        form_fields = response.context["adminform"].form.fields
        self.assertNotIn("status", form_fields)

    def test_publisher_sees_status(self):
        admin_user = get_user_model().objects.create_superuser("root", "r@x.co", "pw")
        self.client.force_login(admin_user)
        response = self.client.get(reverse("admin:cms_article_add"))
        self.assertIn("status", response.context["adminform"].form.fields)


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
