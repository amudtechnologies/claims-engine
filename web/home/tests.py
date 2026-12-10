import dataclasses
from datetime import date
from unittest import mock

from django.test import TestCase

from . import radars
from .models import CompanyProfile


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
            '<h1><span class="accent-word">Inteligencia patrimonial</span> para identificar y '
            'recuperar <span class="accent-word">dinero, activos y derechos económicos</span></h1>',
        )
        self.assertNotContains(response, "Radar de acreencias")

    def test_home_sections_in_order(self):
        """D33: solutions (radars), the problem, what we do, about, trust, then the closing
        search to /resultados/ — no commercial contact, nothing deposit-specific
        outside the radar card."""
        html = self.client.get("/").content.decode()
        markers = [
            "Nuestras soluciones",
            "El dinero, los activos y los derechos económicos que no se identifican a tiempo",
            "Identificamos dinero, activos y derechos económicos para facilitar su recuperación",
            "Tecnología propia al servicio de la recuperación patrimonial",
            "Información tratada con rigor y responsabilidad",
            "Consultar un número de identificación",
        ]
        positions = [html.index(m) for m in markers]
        self.assertEqual(positions, sorted(positions))
        main = html[html.index("<main>"):html.index("</main>")]
        # «Sobre Amud» points down to the footer's «Contacto» column, shown only
        # when that column is (no contact details here, so neither is).
        self.assertNotIn("Contactar a Amud", main)
        self.assertNotIn("wa.me/", main)
        self.assertNotIn("fuentes oficiales", main)
        self.assertNotIn("data-search-scope", main)
        # Two searches on the page, two distinct field ids.
        self.assertEqual(main.count('id="document-number"'), 1)
        self.assertEqual(main.count('id="search-again-number"'), 1)

    def test_home_carries_company_concept_and_site_schema(self):
        response = self.client.get("/")
        self.assertNotContains(response, 'id="como-trabajamos"')
        self.assertNotContains(response, 'id="que-hacemos"')
        self.assertContains(response, '"@type": "WebSite"')
        self.assertContains(response, '"@type": "Organization"')
        self.assertNotContains(response, "One Organization node")  # template comment never leaks
        # The home description is the company's, not one radar's.
        self.assertNotContains(response, 'name="description" content="Consulte gratis')

    def test_nav_and_footer(self):
        """D35: no masthead, no «Inicio» (the logo goes home), no «Nosotros»;
        «Soluciones» lists the active radars; the footer has the
        Soluciones and Contacto columns; CMS pages flagged for it sit in the bottom bar."""
        CompanyProfile.objects.get_or_create(
            defaults=dict(
                name="Amud", nit="1", phone="", email="a@b.co", address="", description="d"
            )
        )
        html = self.client.get("/").content.decode()
        nav = html[html.index('<header class="nav">'):html.index("</header>")]
        self.assertNotIn("masthead", html)
        self.assertNotIn(">Inicio<", nav)
        self.assertIn("Soluciones", nav)
        self.assertIn('class="nav-dd-item" href="/depositos-judiciales/"', nav)
        self.assertNotIn("Nosotros", nav)
        footer = html[html.index('<footer class="footer">'):html.index("</footer>")]
        # Soluciones, Recursos and Contacto; Compañía only with live pages.
        self.assertEqual(footer.count('class="footer-col-title"'), 3)
        self.assertIn('<h2 class="footer-col-title">Recursos</h2>', footer)
        self.assertIn('<h2 class="footer-col-title">Soluciones</h2>', footer)
        self.assertIn('<h2 class="footer-col-title">Contacto</h2>', footer)
        self.assertIn('<li><a href="/depositos-judiciales/">Depósitos judiciales</a></li>', footer)
        self.assertIn('class="footer-cta"', footer)


class RadarRegistryTests(TestCase):
    def test_judicial_deposits_registers_itself(self):
        spec = {r.slug: r for r in radars.all_radars()}["depositos-judiciales"]
        self.assertTrue(spec.is_active)
        self.assertEqual(spec.landing_url_name, "judicial_deposits:index")

    def test_home_radars_section_lists_active_radars(self):
        response = self.client.get("/")
        self.assertContains(response, 'id="radares"')
        # The radar draws its own card (D33): title, what the money is, the
        # legal terms and its figures, with its own stylesheet.
        self.assertContains(response, "Depósitos judiciales")
        self.assertContains(response, "Susceptibles de prescripción")
        self.assertContains(response, "20 días hábiles")
        self.assertContains(response, "Ley 1743 de 2014")
        self.assertContains(
            response, 'href="/depositos-judiciales/" class="radar-list-item radar-card"'
        )
        # A card, not the landing block.
        self.assertNotContains(response, "Consultar mi NIT o cédula")
        self.assertNotContains(response, "Compact version")  # template comment never leaks
        self.assertContains(response, "css/judicial_deposits.css")
        # Nav and footer scroll to the section instead of opening a page.
        self.assertContains(response, 'href="/#radares"', count=2)

    def test_radares_url_redirects_to_home_section(self):
        response = self.client.get("/radares/")
        self.assertRedirects(response, "/#radares", status_code=301, fetch_redirect_response=False)

    def test_in_development_radar_not_listed(self):
        with mock.patch.dict(radars._REGISTRY, clear=False):
            radars.register(fake_spec())
            response = self.client.get("/")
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

    def test_about_contact_goes_to_the_footer(self):
        CompanyProfile.objects.create(name="Amud", nit="1", email="info@example.co")
        html = self.client.get("/").content.decode()
        main = html[html.index("<main>"):html.index("</main>")]
        self.assertIn('href="#contacto">Contactar a Amud</a>', main)
        self.assertIn('id="contacto"', html)
        self.assertNotIn("wa.me/", main)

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
        self.assertContains(response, "Lo que encontramos para este número")
        self.assertContains(response, "En plazo de reclamo · publicación 2026-2")
        self.assertContains(response, "$ 232.457.445")
        self.assertContains(response, '<strong class="mono">320</strong> depósitos')
        self.assertContains(
            response, 'hasta el <strong class="mono">17/11/2026</strong>, quedan 6 días hábiles'
        )
        self.assertContains(response, "7.980 depósitos")
        self.assertContains(response, "$ 3.701.871.805")
        self.assertContains(response, "Plazo abierto")
        self.assertContains(response, "Susceptibles de prescripción")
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
        # page itself (D29/D31); the site footer's WhatsApp (D36) is not part of it.
        self.assertNotContains(response, 'class="is-active"')
        html = response.content.decode()
        self.assertNotIn("wa.me/", html[html.index("<main>"):html.index("</main>")])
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
        self.assertContains(response, 'jd-tag--first">Primera vez<')
        # The figures show once, in "En plazo de reclamo", not twice.
        self.assertEqual(html.count("141.653.377"), 1)

    def test_first_appearance_keeps_figures_once_the_window_closes(self):
        match = self._match(claim_status="no_reclamable", first_appearance=True)
        response = self._render_results(match)
        self.assertContains(response, "7.980 depósitos")
        self.assertContains(response, 'jd-tag--first">Primera vez<')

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
        self.assertContains(response, "7.980 depósitos")

    def test_results_without_open_window_show_nothing_current(self):
        response = self._render_results(self._match(claim_status="no_reclamable"))
        self.assertContains(response, "7.980 depósitos")
        self.assertContains(response, "Ninguno en plazo")
        self.assertContains(response, "Plazos vencidos")
        self.assertNotContains(response, "Plazo abierto")

    def test_results_without_any_match_show_empty_state(self):
        response = self._render_results(None)
        self.assertContains(response, "Sin hallazgos para este número")
        self.assertContains(response, "Este número no aparece en los radares activos")
        self.assertContains(response, "Depósitos judiciales · sin hallazgos")
        self.assertContains(response, "Antes de descartarlo")
        self.assertContains(response, "Consultar otro número")
        # No inert alerts button (never built, D30) and no «fuentes».
        self.assertNotContains(response, "Avisarme")
        self.assertNotContains(response, "monitoreamos")


class PartyDisplayNameTests(TestCase):
    def test_natural_person_keeps_two_letters_per_word(self):
        from .templatetags.home_extras import party_display_name

        self.assertEqual(
            party_display_name("JUAN  PÉREZ GÓMEZ", "natural_person"), "JU••• PÉ••• GÓ•••"
        )

    def test_other_parties_are_shown_as_is(self):
        from .templatetags.home_extras import party_display_name

        self.assertEqual(party_display_name("BANCO X S.A.", "legal_entity"), "BANCO X S.A.")
        self.assertEqual(party_display_name("BANCO X S.A.", None), "BANCO X S.A.")
        self.assertEqual(party_display_name(None, "natural_person"), "")

    def test_cop_for_type_masks_natural_persons_only(self):
        from .templatetags.home_extras import cop_for_type

        self.assertEqual(cop_for_type(36_161_788, "natural_person"), "$ 36.•••.•••")
        self.assertEqual(cop_for_type(36_161_788, "legal_entity"), "$ 36.161.788")
        self.assertEqual(cop_for_type(36_161_788, None), "$ 36.161.788")
