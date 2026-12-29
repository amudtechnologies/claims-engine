import dataclasses
import re
from datetime import date
from unittest import mock
from urllib.parse import unquote

from django.db import DatabaseError
from django.test import TestCase, override_settings

from . import radars
from .models import CompanyProfile, LegalDocument, SearchRateEntry


def fake_spec(**overrides):
    values = dict(
        slug="radar-x",
        name="Radar X",
        problem="p",
        identifies="i",
        audience="a",
        landing_url_name="home:index",
        results_row_template="home/_test_row.html",
        search=lambda raw: None,
        status="in_development",
    )
    values.update(overrides)
    return radars.RadarSpec(**values)


class HomeTests(TestCase):
    def test_home_renders_search(self):
        response = self.client.get("/")
        self.assertContains(response, 'action="/resultados/"')
        self.assertContains(
            response,
            '<h1 id="home-title">Encontramos recursos que pasan inadvertidos</h1>',
        )
        self.assertContains(response, "Consulte con un NIT o una cédula.")
        self.assertNotContains(response, "Radar de acreencias")

    def test_home_is_the_search_over_the_radar_and_the_solutions(self):
        """D45, D55, D58-D64: the home is the search over the
        radar, the solutions, an example with the problems it
        answers, who Amud is and a closing invitation."""
        html = self.client.get("/").content.decode()
        main = html[html.index("<main>") : html.index("</main>")]
        self.assertEqual(main.count("<form"), 1)
        self.assertEqual(main.count('id="document-number"'), 1)
        self.assertEqual(main.count("Conozca Amud<"), 1)
        self.assertNotIn("Conversar con Amud", main)
        for gone in ('id="radares"', "Privacidad y confianza", "wa.me/"):
            self.assertNotIn(gone, main)
        self.assertNotIn("data-search-scope", main)
        self.assertEqual(main.count('class="scan"'), 1)
        self.assertIn('href="/contacto/"', main[main.index("</form>") :])
        # D58: then one card per active radar.
        solutions = main[main.index(">Nuestras soluciones<") :]
        self.assertLess(main.index("</form>"), main.index(">Nuestras soluciones<"))
        active = [r for r in radars.all_radars() if r.is_active]
        self.assertEqual(solutions.count('<a class="solution"'), len(active))
        # D59: the demo's figures are invented, and it says so.
        self.assertIn("Empresa de ejemplo S.A.S.", solutions)
        # D60: who Amud is, in short, leading to «Nosotros».
        self.assertIn('href="/nosotros/"', solutions[solutions.index('class="about-band') :])
        # D61: the closing invitation, back to the search or on to contact.
        invite = solutions[solutions.index('class="invite"') :]
        self.assertIn('href="#buscar"', invite)
        self.assertIn('href="/contacto/"', invite)

    def test_home_carries_company_concept_and_site_schema(self):
        response = self.client.get("/")
        self.assertNotContains(response, 'id="como-trabajamos"')
        self.assertNotContains(response, 'id="que-hacemos"')
        self.assertContains(response, '"@type": "WebSite"')
        self.assertContains(response, '"@type": "Organization"')
        self.assertNotContains(response, "One Organization node")  # template comment never leaks
        # The home description is the company's search, never one radar's.
        html = response.content.decode()
        description = re.search(r'name="description" content="([^"]*)"', html)[1]
        self.assertIn("recursos que su posible titular desconoce", description)
        self.assertNotIn("depósito", description.lower())
        self.assertNotContains(response, "atrimonial")  # «inteligencia patrimonial» retired

    def test_nav_and_footer(self):
        """D55: Inicio · Nosotros · Soluciones (the active radars) · Contacto and the
        «Consultar» button; the footer has the site's links, the radars, the
        legal texts and the independence line, with no statement of its own."""
        from cms.models import Article

        Article.objects.create(slug="guia", title="Guía", status="published")
        CompanyProfile.objects.get_or_create(
            defaults=dict(
                name="Amud",
                nit="1",
                phone="3001234567",
                email="a@b.co",
                address="",
                description="d",
            )
        )
        html = self.client.get("/").content.decode()
        nav = html[html.index('<header class="nav"') : html.index("</header>")]
        self.assertNotIn("masthead", html)
        self.assertIn('<a href="/" class="is-active" aria-current="page">Inicio</a>', nav)
        self.assertLess(nav.index(">Inicio<"), nav.index(">Nosotros<"))
        self.assertLess(nav.index(">Nosotros<"), nav.index("Soluciones"))
        self.assertLess(nav.index("Soluciones"), nav.index(">Contacto<"))
        # To the page's own search when it opens with one, else the home's.
        self.assertIn('<a class="btn btn--small" href="#buscar">Consultar</a>', nav)
        self.assertContains(self.client.get("/nosotros/"), 'href="/#buscar">Consultar</a>')
        self.assertIn('class="nav-dd-item" href="/depositos-judiciales/"', nav)
        for gone in ("Compañía", "Recursos", "Consultar gratis"):
            self.assertNotIn(gone, nav)
        footer = html[html.index('<footer class="footer">') : html.index("</footer>")]
        self.assertIn('<a href="/">Inicio</a>', footer)
        self.assertIn('<a href="/#buscar">Consultar</a>', footer)
        self.assertIn('<a href="/contacto/">Contacto</a>', footer)
        self.assertIn('<a href="/depositos-judiciales/">Depósitos judiciales</a>', footer)
        self.assertIn(
            "Empresa privada e independiente. No pertenece al Estado ni está vinculada "
            "a ninguna entidad gubernamental.",
            footer,
        )
        self.assertIn('<a href="/guias/">Artículos</a>', footer)
        self.assertNotIn("mailto:", footer)  # it lives on the contact page (D47)


class AboutPageTests(TestCase):
    """D41: «Nosotros» is home's own page, not a CMS page."""

    def test_about_page(self):
        response = self.client.get("/nosotros/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home/about.html")
        self.assertContains(response, "css/about.css")
        self.assertContains(response, '<h1 id="about-title"')
        html = response.content.decode()
        main = html[html.index("<main>") : html.index("</main>")]
        # D55: who Amud is, the problems, the four stages, its solutions, a search.
        markers = [
            "De recursos dispersos a resultados concretos",
            "No pertenece al Estado ni está vinculada a ninguna entidad gubernamental.",
            "Lo que no se conoce no se puede recuperar",
            "Del primer indicio al resultado",
            'id="soluciones"',
            'action="/resultados/"',
        ]
        positions = [main.index(m) for m in markers]
        self.assertEqual(positions, sorted(positions))
        # No commercial contact in the page body: only the footer's (D36).
        self.assertNotIn("Solicitar una revisión", main)

    def test_about_page_in_sitemap(self):
        self.assertContains(self.client.get("/sitemap.xml"), "/nosotros/</loc>")


class RadarRegistryTests(TestCase):
    def test_judicial_deposits_registers_itself(self):
        spec = {r.slug: r for r in radars.all_radars()}["depositos-judiciales"]
        self.assertTrue(spec.is_active)
        self.assertEqual(spec.landing_url_name, "judicial_deposits:index")

    def test_about_radars_section_lists_active_radars(self):
        response = self.client.get("/nosotros/")
        self.assertContains(response, 'id="soluciones"')
        # The home's own cards (D58, D66): the radar's name and what it finds.
        self.assertContains(response, '<a class="solution" href="/depositos-judiciales/"', count=1)
        self.assertContains(response, "Identifica depósitos susceptibles de prescripción")
        # A card, not the landing block.
        self.assertNotContains(response, "Consultar mi NIT o cédula")
        self.assertNotContains(response, "Compact version")  # template comment never leaks
        # The phone menu's «Soluciones» opens the section.
        self.assertContains(response, "<summary>Soluciones", count=1)

    def test_radares_url_redirects_to_the_solutions_section(self):
        response = self.client.get("/radares/")
        self.assertRedirects(
            response, "/nosotros/#soluciones", status_code=301, fetch_redirect_response=False
        )

    def test_in_development_radar_not_listed(self):
        with mock.patch.dict(radars._REGISTRY, clear=False):
            radars.register(fake_spec())
            response = self.client.get("/nosotros/")
        self.assertNotContains(response, "Radar X")
        self.assertNotContains(response, "En desarrollo")

    def test_active_radars_sort_before_in_development(self):
        with mock.patch.dict(radars._REGISTRY, clear=False):
            radars.register(fake_spec(name="AAA primero alfabético"))
            ordered = [r.slug for r in radars.all_radars()]
        self.assertEqual(ordered[0], "depositos-judiciales")

    def test_invalid_slug_rejected(self):
        with self.assertRaises(ValueError):
            radars.register(fake_spec(slug="Not A Slug"))


class ResultsTests(TestCase):
    def test_empty_query_redirects_home(self):
        self.assertRedirects(self.client.get("/resultados/"), "/", fetch_redirect_response=False)

    def test_unavailable_when_no_radar_has_data(self):
        with mock.patch.dict(radars._REGISTRY, {}, clear=True):
            response = self.client.get("/resultados/?nit=900123456")
        self.assertContains(response, "no está disponible")
        self.assertContains(response, "noindex")

    def test_invalid_number_message(self):
        with mock.patch("judicial_deposits.core_cache.is_synced", return_value=True):
            response = self.client.get("/resultados/?nit=12")
        self.assertContains(response, "Revise el número")

    def _render_results(self, match):
        spec = {r.slug: r for r in radars.all_radars()}["depositos-judiciales"]
        patched = fake_spec(
            slug=spec.slug,
            name=spec.name,
            status="active",
            results_row_template=spec.results_row_template,
            search=lambda raw: match,
            is_available=lambda: True,
        )
        with mock.patch.dict(radars._REGISTRY, {spec.slug: patched}, clear=True):
            return self.client.get("/resultados/?nit=890300279")

    def _match(self, claimable=None, claim_status="reclamable", first_appearance=False):
        return radars.RadarMatch(
            document_number="890300279",
            party_name="ACME SAS",
            source_declared_name=None,
            document_type="legal_entity",
            rues_active=True,
            finding_count=7980,
            total_amount_cop=3_701_871_805,
            detail_url="/depositos-judiciales/resultado/?nit=890300279",
            extra={
                "claim_status": claim_status,
                "claimable": claimable,
                "first_appearance": first_appearance,
            },
        )

    def test_results_render_each_radars_own_row(self):
        CompanyProfile.objects.create(
            name="Amud", nit="1", phone="1", email="info@example.co", address="x", description="d"
        )
        claimable = {
            "period": "2026-2",
            "count": 320,
            "amount_cop": 232_457_445,
            "closes_on": date(2026, 11, 17),
            "business_days_left": 6,
        }
        response = self._render_results(self._match(claimable))
        self.assertContains(response, "ACME SAS")
        self.assertContains(response, 'NIT <strong class="mono">890300279</strong>')
        self.assertNotContains(response, "registro mercantil")
        # D34: one card per radar — what can still be claimed first, the
        # history beside it.
        self.assertContains(response, "Hallazgos por radar")
        self.assertContains(response, "<p>Publicación 2026-2</p>")
        self.assertContains(response, "$ 232.457.445")
        self.assertContains(response, '<strong class="mono">320</strong> depósitos')
        self.assertContains(
            response, 'hasta el <strong class="mono">17/11/2026</strong>, quedan 6 días hábiles'
        )
        self.assertContains(response, '<dd class="mono">7.980</dd>')
        self.assertContains(response, "$ 3.701.871.805")
        self.assertContains(response, "Plazo abierto")
        self.assertContains(response, 'aria-label="Ver detalle de Depósitos judiciales"')
        self.assertContains(
            response,
            "Aparecer en una publicación no confirma que el dinero le corresponda ni que "
            "siga sin entregarse.",
        )
        self.assertContains(response, "Radares revisados: <strong>Depósitos judiciales</strong>")
        self.assertContains(response, "Consultar otro número")
        self.assertContains(response, 'content="noindex,nofollow"')
        # A per-query page: no nav item is active, and no contact in the
        # page itself (D29/D31).
        self.assertNotContains(response, 'class="is-active"')
        html = response.content.decode()
        main = html[html.index("<main>") : html.index("</main>")]
        self.assertNotIn("wa.me/", main)
        self.assertNotIn("/contacto/", main)
        # The shared page never explains one radar (D34).
        self.assertNotContains(response, "Cómo leer")

    def test_first_appearance_replaces_repeated_history(self):
        claimable = {
            "period": "2026-2",
            "count": 4,
            "amount_cop": 141_653_377,
            "closes_on": date(2026, 12, 31),
            "business_days_left": 27,
        }
        match = dataclasses.replace(
            self._match(claimable, first_appearance=True),
            finding_count=4,
            total_amount_cop=141_653_377,
        )
        response = self._render_results(match)
        html = response.content.decode()
        self.assertContains(response, "<dd>Primera vez</dd>")
        # The figures show once, in the claimable block, not twice.
        self.assertEqual(html.count("141.653.377"), 1)

    def test_first_appearance_keeps_figures_once_the_window_closes(self):
        match = self._match(claim_status="no_reclamable", first_appearance=True)
        response = self._render_results(match)
        self.assertContains(response, '<dd class="mono">7.980</dd>')
        self.assertContains(response, "histórico · Primera vez</dt>")

    def test_returning_party_shows_history_figures(self):
        claimable = {
            "period": "2026-2",
            "count": 320,
            "amount_cop": 232_457_445,
            "closes_on": date(2026, 11, 17),
            "business_days_left": 6,
        }
        response = self._render_results(self._match(claimable))
        self.assertNotContains(response, "Primera vez")
        self.assertContains(response, '<dd class="mono">7.980</dd>')

    def test_results_without_open_window_show_nothing_current(self):
        response = self._render_results(self._match(claim_status="no_reclamable"))
        self.assertContains(response, '<dd class="mono">7.980</dd>')
        self.assertContains(response, "Ninguno en plazo")
        self.assertContains(response, "Plazos vencidos")
        self.assertNotContains(response, "Plazo abierto")

    def test_results_without_any_match_show_empty_state(self):
        response = self._render_results(None)
        self.assertContains(response, "Sin hallazgos para este número")
        self.assertContains(response, "Este número no aparece en los radares activos")
        self.assertContains(response, "Radares revisados: <strong>Depósitos judiciales</strong>")
        self.assertContains(response, "Antes de descartarlo")
        self.assertContains(response, "Consultar otro número")
        # No inert alerts button (never built, D30) and no «fuentes».
        self.assertNotContains(response, "Avisarme")
        # One contact, under the «no descarta» note, to the contact page (D47).
        self.assertContains(response, ">Solicitar una revisión</span>", count=1)
        self.assertContains(response, 'class="btn" href="/contacto/?nit=', count=1)
        self.assertNotContains(response, "monitoreamos")


def _party(document_type, document_number="52255017"):
    return mock.Mock(document_type=document_type, document_number=document_number)


class PartyMaskingTests(TestCase):
    """home_extras.masks_party: who gets masked (D29, D40)."""

    def test_rues_classification_decides_when_present(self):
        from .templatetags.home_extras import masks_party

        self.assertTrue(masks_party("natural_person", "890300279"))
        self.assertFalse(masks_party("legal_entity", "52255017"))

    def test_unclassified_company_nit_shape_is_shown(self):
        from .templatetags.home_extras import masks_party

        for number in ("890300279", "8903002791", "900.123.456-7", "999999999"):
            self.assertFalse(masks_party(None, number), number)

    def test_every_other_unclassified_number_is_masked(self):
        from .templatetags.home_extras import masks_party

        # Older cédulas, newer 10-digit ones, odd shapes, nothing at all.
        for number in ("52255017", "7397495", "1020304050", "123", "79000000000", "", None):
            self.assertTrue(masks_party(None, number), number)

    def test_masked_name_keeps_two_letters_per_word(self):
        from .templatetags.home_extras import party_display_name

        self.assertEqual(
            party_display_name("JUAN  PÉREZ GÓMEZ", _party("natural_person")), "JU••• PÉ••• GÓ•••"
        )
        self.assertEqual(party_display_name("JUAN PÉREZ", _party(None)), "JU••• PÉ•••")

    def test_company_names_are_shown_as_is(self):
        from .templatetags.home_extras import party_display_name

        self.assertEqual(
            party_display_name("BANCO X S.A.", _party("legal_entity")), "BANCO X S.A."
        )
        self.assertEqual(
            party_display_name("BANCO X S.A.", _party(None, "890300279")), "BANCO X S.A."
        )
        self.assertEqual(party_display_name(None, _party("natural_person")), "")

    def test_cop_for_party(self):
        from .templatetags.home_extras import cop_for_party

        self.assertEqual(cop_for_party(36_161_788, _party("natural_person")), "$ 36.•••.•••")
        self.assertEqual(cop_for_party(36_161_788, _party(None)), "$ 36.•••.•••")
        self.assertEqual(cop_for_party(36_161_788, _party("legal_entity")), "$ 36.161.788")
        self.assertEqual(cop_for_party(36_161_788, _party(None, "890300279")), "$ 36.161.788")


class LegalDocumentTests(TestCase):
    def setUp(self):
        # Migration 0008 leaves an empty row per seeded draft page.
        LegalDocument.objects.all().delete()

    def footer_legal(self):
        html = self.client.get("/").content.decode()
        start = html.find('<nav class="footer-legal"')
        return html[start : html.index("</footer>")] if start != -1 else ""

    def test_served_at_fixed_path_with_sanitized_body(self):
        LegalDocument.objects.create(
            kind=LegalDocument.Kind.TERMS, body="<p>Condiciones.</p><script>x()</script>"
        )
        response = self.client.get("/terminos-y-condiciones/")
        self.assertContains(response, '<h1>Términos y condiciones</h1>')
        self.assertContains(response, "Condiciones.")
        self.assertNotContains(response, "<script>x()")

    def test_without_content_it_is_not_public(self):
        LegalDocument.objects.create(kind=LegalDocument.Kind.DATA_POLICY, body="<p><br></p>")
        self.assertEqual(self.client.get("/politica-de-tratamiento-de-datos/").status_code, 404)
        self.assertEqual(self.client.get("/terminos-y-condiciones/").status_code, 404)
        self.assertNotIn("Política", self.footer_legal())

    def test_footer_lists_terms_then_policy_with_custom_title(self):
        LegalDocument.objects.create(kind=LegalDocument.Kind.DATA_POLICY, body="<p>Datos.</p>")
        LegalDocument.objects.create(
            kind=LegalDocument.Kind.TERMS, title="Términos de uso", body="<p>Uso.</p>"
        )
        legal = self.footer_legal()
        self.assertLess(legal.index(">Términos de uso<"), legal.index(">Política de tratamiento"))
        self.assertIn('href="/politica-de-tratamiento-de-datos/"', legal)

    def test_in_sitemap_only_with_content(self):
        LegalDocument.objects.create(kind=LegalDocument.Kind.TERMS, body="<p>Uso.</p>")
        LegalDocument.objects.create(kind=LegalDocument.Kind.DATA_POLICY)
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/terminos-y-condiciones/", xml)
        self.assertNotIn("/politica-de-tratamiento-de-datos/", xml)


@override_settings(SEARCH_RATE_LIMITS=[(20, 60), (200, 86400)], SEARCH_RATE_LIMIT_TRUSTED_PROXIES=0)
class SearchRateLimitTests(TestCase):
    """home/ratelimit.py: distinct numbers per client, shared by every per-query page."""

    def setUp(self):
        SearchRateEntry.objects.all().delete()

    def search(self, number, path="/resultados/", **extra):
        return self.client.get(path, {"nit": number}, **extra)

    def test_blocks_after_the_per_minute_limit_with_a_friendly_page(self):
        for i in range(20):
            self.assertNotEqual(self.search(f"90000000{i:02d}").status_code, 429)
        response = self.search("9000000099")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)
        body = response.content.decode()
        self.assertIn("Ha realizado muchas consultas en poco tiempo", body)
        self.assertNotIn("9000000099", body)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow, noarchive")

    def test_repeating_the_same_number_is_never_counted(self):
        for _ in range(50):
            self.assertNotEqual(self.search("900123456").status_code, 429)
        # Formatting variants of the same number are the same search.
        self.assertNotEqual(self.search("900.123.456").status_code, 429)
        for i in range(19):
            self.assertNotEqual(self.search(f"80000000{i:02d}").status_code, 429)
        self.assertEqual(self.search("7000000000").status_code, 429)

    def test_budget_is_shared_between_results_and_radar_detail(self):
        for i in range(10):
            self.search(f"90000000{i:02d}")
            self.search(f"80000000{i:02d}", path="/depositos-judiciales/resultado/")
        self.assertEqual(
            self.search("7000000000", path="/depositos-judiciales/resultado/").status_code, 429
        )
        self.assertEqual(self.search("7000000001").status_code, 429)

    @override_settings(SEARCH_RATE_LIMITS=[(3, 86400)])
    def test_daily_limit(self):
        for i in range(3):
            self.search(f"90000000{i:02d}")
        response = self.search("9000000099")
        self.assertEqual(response.status_code, 429)
        self.assertIn("más tarde", response.content.decode())

    def test_clients_are_counted_separately_and_empty_searches_are_free(self):
        for i in range(20):
            self.search(f"90000000{i:02d}", REMOTE_ADDR="203.0.113.1")
        self.assertEqual(self.search("1", REMOTE_ADDR="203.0.113.1").status_code, 429)
        self.assertNotEqual(self.search("1", REMOTE_ADDR="203.0.113.2").status_code, 429)
        self.assertEqual(
            self.client.get("/resultados/", REMOTE_ADDR="203.0.113.1").status_code, 302
        )

    @override_settings(SEARCH_RATE_LIMIT_TRUSTED_PROXIES=2)
    def test_spoofed_forwarded_for_does_not_change_the_client(self):
        for i in range(21):
            response = self.search(
                f"90000000{i:02d}",
                HTTP_X_FORWARDED_FOR=f"198.51.100.{i}, 8.8.4.4, 10.0.0.5",
                REMOTE_ADDR="172.17.0.1",
            )
        self.assertEqual(response.status_code, 429)

    @override_settings(SEARCH_RATE_LIMIT_TRUSTED_PROXIES=2)
    def test_a_private_client_address_is_not_limited(self):
        # A wrong proxy count must not put every visitor in one bucket.
        for i in range(25):
            response = self.search(
                f"90000000{i:02d}", HTTP_X_FORWARDED_FOR="10.0.0.5", REMOTE_ADDR="172.17.0.1"
            )
        self.assertNotEqual(response.status_code, 429)

    def test_ipv6_is_counted_per_64(self):
        for i in range(20):
            self.search(f"90000000{i:02d}", REMOTE_ADDR=f"2001:db8:1:2::{i + 1:x}")
        self.assertEqual(self.search("1", REMOTE_ADDR="2001:db8:1:2::ffff").status_code, 429)
        self.assertNotEqual(self.search("1", REMOTE_ADDR="2001:db8:1:3::1").status_code, 429)

    @override_settings(SEARCH_RATE_LIMITS=[])
    def test_limit_can_be_turned_off(self):
        for i in range(25):
            self.assertNotEqual(self.search(f"90000000{i:02d}").status_code, 429)

    def test_database_failure_serves_the_search(self):
        with mock.patch(
            "home.ratelimit.SearchRateEntry.objects.filter", side_effect=DatabaseError("down")
        ):
            self.assertNotEqual(self.search("900123456").status_code, 429)

    def test_stores_neither_the_address_nor_the_number(self):
        self.search("900123456", REMOTE_ADDR="8.8.8.8")
        entry = SearchRateEntry.objects.get()
        self.assertNotIn("900123456", entry.document)
        self.assertNotIn("8.8.8.8", entry.client)

    def test_a_blocked_number_is_not_recorded_as_searched(self):
        for i in range(20):
            self.search(f"90000000{i:02d}")
        self.assertEqual(self.search("7000000000").status_code, 429)
        self.assertEqual(SearchRateEntry.objects.count(), 20)
        self.assertEqual(self.search("7000000000").status_code, 429)


class CanonicalHostTests(TestCase):
    """docs/seo-strategy.md, «Host canónico»: one public host."""

    @override_settings(
        CANONICAL_HOST="www.amudtech.com",
        ALLOWED_HOSTS=[
            "www.amudtech.com", "env.elasticbeanstalk.com", "amudtech.com", "10.0.0.5",
        ],
    )
    def test_other_named_hosts_redirect_with_path_and_query(self):
        for host in ("env.elasticbeanstalk.com", "amudtech.com"):
            response = self.client.get("/nosotros/?a=1", HTTP_HOST=host)
            self.assertEqual(response.status_code, 301)
            self.assertEqual(response["Location"], "https://www.amudtech.com/nosotros/?a=1")

    @override_settings(
        CANONICAL_HOST="www.amudtech.com",
        ALLOWED_HOSTS=["www.amudtech.com", "10.0.0.5"],
    )
    def test_canonical_and_ip_hosts_are_served(self):
        response = self.client.get("/nosotros/", HTTP_HOST="www.amudtech.com")
        self.assertEqual(response.status_code, 200)
        # The load balancer's health checks use the instance's IP.
        self.assertEqual(self.client.get("/", HTTP_HOST="10.0.0.5").status_code, 200)

    def test_no_redirect_without_a_canonical_host(self):
        self.assertEqual(self.client.get("/nosotros/").status_code, 200)


class SeoCopyTests(TestCase):
    """docs/seo-strategy.md: the entity definition, the monitoring layer and
    the company schema."""

    def test_organization_schema_has_no_retired_term(self):
        response = self.client.get("/nosotros/")
        self.assertContains(response, '"legalName": "Amud Technologies S.A.S."')
        self.assertContains(response, "Seguimiento de procesos judiciales")
        self.assertNotContains(response, "atrimonial")
        self.assertContains(response, '"@type": "AboutPage"')

    def test_monitoring_layer_names_judicial_follow_up(self):
        response = self.client.get("/nosotros/")
        self.assertContains(
            response,
            "seguimiento de los procesos judiciales y de sus actuaciones",
        )

    def test_landing_title_reads_as_text_and_names_judicial_titles(self):
        response = self.client.get("/depositos-judiciales/")
        self.assertContains(
            response,
            '<h1 id="jdl-title">Recursos detenidos en depósitos judiciales</h1>',
        )
        self.assertContains(response, "también llamados títulos judiciales")
        self.assertContains(
            response,
            "<title>Consulta de depósitos judiciales por NIT o cédula - Amud Technologies</title>",
            html=True,
        )

    def test_social_card_is_the_large_image(self):
        response = self.client.get("/nosotros/")
        self.assertContains(response, "img/og-image")
        self.assertContains(response, '<meta property="og:image:width" content="1200">')
        self.assertContains(response, '<meta name="twitter:card" content="summary_large_image">')


class FooterDescriptionTests(TestCase):
    def test_description_comes_from_the_company_profile(self):
        def footer():
            html = self.client.get("/").content.decode()
            return html[html.index('<footer class="footer">') : html.index("</footer>")]

        CompanyProfile.objects.all().delete()
        self.assertNotIn("Inteligencia sobre", footer())
        CompanyProfile.objects.create(name="Amud", description="Texto del perfil")
        self.assertIn("<p>Texto del perfil</p>", footer())


class SearchFormTests(TestCase):
    """Every search is one box (home/_search_form.html, D55)."""

    def test_only_the_number_is_sent(self):
        for path in ("/", "/nosotros/", "/depositos-judiciales/"):
            html = self.client.get(path).content.decode()
            for form in re.findall(r"<form.*?</form>", html, re.S):
                named = [f for f in re.findall(r"<input[^>]*>", form) if "name=" in f]
                sent = [f for f in named if 'form=""' not in f]
                self.assertEqual(len(sent), 1)
                self.assertIn('name="nit"', sent[0])
                # Both acceptances are required, script or no script.
                self.assertEqual(form.count('type="checkbox" required'), 2)

    def test_no_example_number(self):
        self.assertNotContains(self.client.get("/depositos-judiciales/"), "de ejemplo")


class ContactPageTests(TestCase):
    """The contact page (D46): two channels, no form."""

    def test_channels_come_from_the_company_profile(self):
        CompanyProfile.objects.update_or_create(
            pk=1, defaults={"email": "contacto@example.com", "phone": "300 123 4567"}
        )
        html = self.client.get("/contacto/").content.decode()
        main = html[html.index("<main>") : html.index("</main>")]
        self.assertIn('href="mailto:contacto@example.com"', main)
        self.assertIn('href="https://wa.me/573001234567"', main)  # nothing prefilled
        self.assertLess(main.index("mailto:"), main.index("wa.me/"))
        self.assertNotIn("<form", main)
        self.assertNotIn("300 123 4567", main)

    def test_channel_left_out_when_the_profile_has_none(self):
        CompanyProfile.objects.update_or_create(pk=1, defaults={"email": "", "phone": ""})
        response = self.client.get("/contacto/")
        self.assertNotContains(response, "mailto:")
        self.assertNotContains(response, "wa.me/")

    def test_linked_from_nav_footer_and_sitemap(self):
        html = self.client.get("/contacto/").content.decode()
        self.assertIn('href="/contacto/" class="is-active" aria-current="page">Contacto</a>', html)
        footer = html[html.index("<footer") :]
        self.assertIn('<a href="/contacto/">Contacto</a>', footer)
        self.assertContains(self.client.get("/sitemap.xml"), "/contacto/")

    def _message(self, query):
        """The contact page's WhatsApp message and email body for `query`."""
        CompanyProfile.objects.update_or_create(
            pk=1, defaults={"email": "contacto@example.com", "phone": "300 123 4567"}
        )
        html = self.client.get("/contacto/" + query).content.decode().replace("&amp;", "&")
        whatsapp = re.search(r'href="https://wa\.me/573001234567(?:\?text=([^"]*))?"', html)
        email = re.search(r'href="mailto:contacto@example\.com(?:\?[^"]*body=([^"]*))?"', html)
        self.assertEqual(whatsapp[1], email[1])
        return unquote(whatsapp[1] or "")

    def test_message_names_the_number_consulted(self):
        self.assertEqual(
            self._message("?nit=890300279&tipo=nit&radar=depositos-judiciales&hallazgos=1"),
            "Hola, consulté el NIT 890300279 en Amud Technologies y quiero conocer más "
            "detalles sobre los depósitos encontrados y recibir más información sobre "
            "sus servicios.",
        )
        self.assertEqual(
            self._message(
                "?nit=890300279&tipo=nit&radar=depositos-judiciales&hallazgos=1&informe=1"
            ),
            "Hola, consulté el NIT 890300279 en Amud Technologies y quiero solicitar el "
            "informe completo de los depósitos encontrados.",
        )
        self.assertIn(
            "consulté la cédula 52255017 en",
            self._message("?nit=52255017&tipo=cedula&radar=depositos-judiciales&hallazgos=1"),
        )
        self.assertIn(
            "no aparecieron depósitos judiciales",
            self._message("?nit=900123456&radar=depositos-judiciales"),
        )
        self.assertIn(
            "consulté el número 900123456 en Amud Technologies, no aparecieron hallazgos",
            self._message("?nit=900123456"),
        )

    def test_message_ignores_anything_that_is_not_a_number(self):
        for query in ("", "?nit=", "?nit=12", "?nit=hola", "?nit=" + "9" * 40):
            self.assertEqual(self._message(query), "")
        self.assertNotIn("<b>", self._message("?nit=900123456<b>&tipo=<b>&radar=<b>"))

    def test_a_page_with_a_number_is_not_indexed_or_cached(self):
        response = self.client.get("/contacto/?nit=900123456")
        self.assertIn("noindex", response["X-Robots-Tag"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotIn("X-Robots-Tag", self.client.get("/contacto/"))
