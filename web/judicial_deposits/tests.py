import dataclasses
import io
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock, skipUnless

import duckdb
from django.core.management import call_command
from django.test import TestCase, override_settings
from home.templatetags.home_extras import cop

from . import core_cache, corpus_stats, history, insights, party_search, preview, radar
from .models import ClaimWindow
from .party_search import Deposit, PartySearchResult
from .templatetags.jd_charts import axis_ticks, cop_short


class LandingTests(TestCase):
    def test_landing_renders_without_a_party_search(self):
        response = self.client.get("/depositos-judiciales/")
        self.assertContains(response, '<h1 id="jdl-title" class="jdl-title serif">')
        for section_id in ("buscar", "plazo", "reclamar", "preguntas"):
            self.assertContains(response, f'id="{section_id}"')
        # Its own search in the hero, straight to this radar's detail page;
        # the closing one is the detail page's: this radar selected, or
        # every radar (D32). Nobody has searched yet: never «otro número».
        self.assertContains(
            response, 'method="get" action="/depositos-judiciales/resultado/"', count=2
        )
        self.assertContains(response, '<span class="btn-label">Consultar</span>', count=2)
        self.assertContains(response, 'value="all" data-action="/resultados/"')
        self.assertContains(response, 'name="nit"', count=2)
        self.assertContains(response, ">Consultar un número</h2>")
        self.assertNotContains(response, "otro número")
        self.assertContains(response, "Susceptibles de prescripción")
        self.assertContains(response, "figura en algún depósito judicial")
        self.assertNotContains(response, "según la publicación")
        # The chart cards are tabs: the script that drives them is loaded.
        self.assertContains(response, "js/detail_tabs.js")
        # The old fictitious demo and the per-request counter are gone.
        self.assertNotContains(response, "Demostración")
        self.assertNotContains(response, "Registros encontrados")
        self.assertNotContains(response, "js-counter")
        # Structured data matches what the page shows: the service and its trail.
        self.assertContains(response, '"@type": "Service"')
        self.assertContains(response, "BreadcrumbList")
        self.assertContains(response, "título judicial")

    def test_claim_section_says_claiming_is_direct_and_has_one_contact(self):
        response = self.client.get("/depositos-judiciales/")
        html = response.content.decode()
        claim = html[html.index('id="reclamar"') : html.index('id="preguntas"')]
        # Claiming directly comes first, then what Amud adds (D45).
        self.assertLess(
            claim.index("Siempre puede reclamar directamente y sin costo"),
            claim.index("¿Qué aporta Amud?"),
        )
        self.assertIn("sin recurrir a los servicios de Amud ni de ningún tercero", claim)
        self.assertIn(
            'href="https://www.ramajudicial.gov.co/web/unidad-de-presupuesto/'
            'depositos-judiciales-ley-1743"',
            claim,
        )
        self.assertIn(
            "No pertenece al Estado ni está vinculada a ninguna entidad gubernamental.", claim
        )
        # The section's one contact goes to the contact page (D47).
        self.assertNotIn("wa.me/", html)
        self.assertIn('href="/contacto/"><span>Conversar con Amud</span>', claim)

    def test_latest_publication_panel(self):
        latest = corpus_stats.LatestPublication("2026-2", 65618, 35_784_171_853, 1463)
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 11, 19), closes_on=date(2026, 12, 17)
        )
        with (
            mock.patch.object(core_cache, "is_synced", return_value=True),
            mock.patch.object(corpus_stats, "latest_publication", return_value=latest),
            mock.patch.object(corpus_stats, "corpus_charts", return_value=None),
            mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 28)),
        ):
            html = self.client.get("/depositos-judiciales/").content.decode()
        self.assertIn("Periodo vigente", html)
        # The landing never names the source's publications.
        self.assertNotIn("publicación de la Rama Judicial", html)
        self.assertNotIn("publicaciones de la Rama Judicial", html)
        self.assertNotIn("¿De dónde sale la información?", html)
        self.assertIn("65.618", html)
        self.assertIn("$ 35.784.171.853", html)
        self.assertIn('Hasta el <strong class="mono">17/12/2026</strong>', html)
        self.assertIn("2026-2 · hasta el 17/12/2026", html)
        # Opened 19/11, 13 business days left on 28/11: 7 segments elapsed.
        self.assertEqual(html.count('<span class="is-elapsed">'), 7)
        self.assertIn("de 20 días hábiles", html)
        # Closed window: a neutral panel, no countdown, nothing on the timeline.
        with (
            mock.patch.object(core_cache, "is_synced", return_value=True),
            mock.patch.object(corpus_stats, "latest_publication", return_value=latest),
            mock.patch.object(corpus_stats, "corpus_charts", return_value=None),
            mock.patch("django.utils.timezone.localdate", return_value=date(2027, 1, 10)),
        ):
            html = self.client.get("/depositos-judiciales/").content.decode()
        self.assertIn("Último periodo", html)
        self.assertIn("Plazo vencido", html)
        self.assertIn('venció el <strong class="mono">17/12/2026</strong>', html)
        self.assertNotIn("jdl-segs", html)
        self.assertNotIn("· hasta el", html)

    def test_landing_never_aggregates_the_corpus_per_request(self):
        # No precomputed file: no section, and the heavy query never runs.
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(corpus_stats, "stats_path", return_value=Path(tmp) / "none.json"),
            mock.patch.object(corpus_stats, "_fetch_slices", side_effect=AssertionError),
        ):
            response = self.client.get("/depositos-judiciales/")
        self.assertNotContains(response, 'id="estadisticas"')

    def test_legacy_nit_query_redirects_to_detail(self):
        response = self.client.get("/depositos-judiciales/?nit=900123456")
        self.assertRedirects(
            response,
            "/depositos-judiciales/resultado/?nit=900123456",
            fetch_redirect_response=False,
        )


class DetailTests(TestCase):
    def test_detail_without_nit_goes_to_landing(self):
        self.assertRedirects(
            self.client.get("/depositos-judiciales/resultado/"),
            "/depositos-judiciales/",
            fetch_redirect_response=False,
        )

    def test_detail_is_noindex_and_handles_unsynced_cache(self):
        with mock.patch("judicial_deposits.views.core_cache.is_synced", return_value=False):
            response = self.client.get("/depositos-judiciales/resultado/?nit=900123456")
        self.assertContains(response, "noindex")
        self.assertContains(response, "no está disponible")

    def test_detail_without_match(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 11, 19), closes_on=date(2026, 12, 17)
        )
        with (
            mock.patch("judicial_deposits.views.core_cache.is_synced", return_value=True),
            mock.patch("judicial_deposits.views.party_search.search_party", return_value=None),
            mock.patch(
                "judicial_deposits.views.party_search.latest_published_period",
                return_value="2026-2",
            ),
            mock.patch(
                "judicial_deposits.views.party_search.published_periods",
                return_value=["2026-1", "2026-2"],
            ),
            mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 28)),
        ):
            response = self.client.get("/depositos-judiciales/resultado/?nit=900.123.456")
        html = response.content.decode()
        # The result frame (D32): who was searched, source and coverage.
        self.assertContains(
            response, '<h1 class="jdr-party-name serif">Sin depósitos asociados</h1>'
        )
        self.assertContains(response, 'Identificación <strong class="mono">900123456</strong>')
        self.assertContains(response, "<dt>Cobertura</dt><dd>2026-1 a 2026-2</dd>")
        self.assertContains(response, "Este número no aparece en las publicaciones revisadas")
        self.assertContains(response, "incluida la publicación vigente")
        self.assertContains(
            response, "<dt>Publicación vigente</dt><dd>2026-2 · plazo hasta el 17/12/2026</dd>"
        )
        # Never a count of publications or deposits reviewed, nor semesters (D31).
        for removed in (
            "publicaciones</strong>",
            "depósitos</strong>",
            "semestre",
            "dos veces al año",
        ):
            self.assertNotIn(removed, html)
        self.assertContains(response, "Antes de descartarlo")
        self.assertContains(response, '<a class="jdr-guide-more" href="/depositos-judiciales/">')
        # The same scoped closing search as a result page.
        self.assertContains(response, 'data-search-scope="search-again-form"')
        self.assertContains(response, 'method="get" action="/depositos-judiciales/resultado/"')
        # One contact, under the «no descarta» note (D32), to the contact page (D47).
        self.assertNotContains(response, "wa.me/")
        self.assertContains(response, 'class="btn btn-primary" href="/contacto/?nit=', count=1)
        self.assertContains(response, "quiere investigarlo más a fondo")
        self.assertNotContains(response, 'id="servicios"')


class RadarContractTests(TestCase):
    def test_search_returns_none_without_a_match(self):
        with mock.patch("judicial_deposits.radar.party_search.search_party", return_value=None):
            self.assertIsNone(radar.search("900123456"))

    def test_spec_points_at_this_apps_own_templates_and_urls(self):
        self.assertEqual(radar.spec.results_row_template, "judicial_deposits/_results_row.html")
        self.assertEqual(radar.spec.landing_url_name, "judicial_deposits:index")

    def test_card_stats_empty_when_unsynced(self):
        with mock.patch("judicial_deposits.radar.core_cache.is_synced", return_value=False):
            self.assertEqual(radar.card_stats(), [])

    def test_card_stats_match_the_landing_figures(self):
        with (
            mock.patch("judicial_deposits.radar.core_cache.is_synced", return_value=True),
            mock.patch("judicial_deposits.radar.party_search") as ps,
        ):
            ps.latest_published_period.return_value = "2026-2"
            ps.total_court_count.return_value = 4598
            ps.total_party_count.return_value = 1_270_000
            ps.total_claim_amount_cop.return_value = 970_428_695_188
            stats = radar.card_stats()
        self.assertEqual(
            stats,
            [
                ("2017–2026", "Historial de datos públicos"),
                ("4.598", "Despachos judiciales analizados"),
                ("1,27M+", "Partes identificadas"),
                ("$ 970.428.695.188", "Valor total de los depósitos identificados a la fecha"),
            ],
        )

    def test_card_shows_corpus_figures_not_the_latest_publication(self):
        from django.template.loader import render_to_string

        stats = [("$ 970.428.695.188", "Valor total de los depósitos identificados a la fecha")]
        html = render_to_string(
            "judicial_deposits/_card.html", {"spec": radar.spec, "stats": stats}
        )
        self.assertIn("$ 970.428.695.188", html)
        self.assertIn("Ley 1743 de 2014", html)
        self.assertNotIn("Publicación", html)


def _deposit(period, amount_cop, court_office="Juzgado 1", court_account=None, name=None):
    return Deposit(
        claim_id=f"{period}-{amount_cop}",
        court_office=court_office,
        court_account=court_account,
        amount_cop=amount_cop,
        constituted_on=date(2020, 1, 1),
        procedural_role="plaintiff",
        period=period,
        source="judicial_deposits",
        source_declared_name=name,
    )


class BusinessDaysTests(TestCase):
    def test_counts_weekdays_through_the_closing_day(self):
        # Sunday 8 Nov → Tuesday 17 Nov 2026: Mon-Fri 9-13 and Tue 17; Mon 16
        # is a public holiday (Independencia de Cartagena, moved to Monday).
        self.assertEqual(party_search.business_days_left(date(2026, 11, 17), date(2026, 11, 8)), 6)

    def test_public_holiday_today_is_not_counted(self):
        self.assertEqual(party_search.business_days_left(date(2026, 11, 17), date(2026, 11, 16)), 1)

    def test_closing_today_leaves_today(self):
        self.assertEqual(party_search.business_days_left(date(2026, 11, 17), date(2026, 11, 17)), 1)

    def test_past_window_has_none_left(self):
        self.assertEqual(party_search.business_days_left(date(2026, 11, 17), date(2026, 11, 18)), 0)


class ClaimableNowTests(TestCase):
    def setUp(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        self.result = PartySearchResult(
            document_number="890300279",
            party_name="ACME SAS",
            document_type="legal_entity",
            rues_active=True,
            deposits=[_deposit("2025-1", 1_000), _deposit("2026-2", 200), _deposit("2026-2", 300)],
        )

    def _search(self, today, latest_period="2026-2"):
        with (
            mock.patch(
                "judicial_deposits.radar.party_search.search_party", return_value=self.result
            ),
            mock.patch(
                "judicial_deposits.radar.party_search.latest_published_period",
                return_value=latest_period,
            ),
            mock.patch("django.utils.timezone.localdate", return_value=today),
        ):
            return radar.search("890300279")

    def test_open_window_on_latest_publication_is_claimable(self):
        match = self._search(date(2026, 11, 8))
        self.assertEqual((match.finding_count, match.total_amount_cop), (3, 1_500))
        self.assertEqual(
            match.extra["claimable"],
            {
                "period": "2026-2",
                "count": 2,
                "amount_cop": 500,
                "closes_on": date(2026, 11, 17),
                "business_days_left": 6,
            },
        )

    def test_expired_window_is_not_claimable(self):
        self.assertIsNone(self._search(date(2026, 11, 18)).extra["claimable"])

    def test_absent_from_latest_publication_is_not_claimable(self):
        self.assertIsNone(
            self._search(date(2026, 11, 8), latest_period="2027-1").extra["claimable"]
        )

    def test_unconfigured_window_is_not_claimable(self):
        ClaimWindow.objects.all().delete()
        self.assertIsNone(self._search(date(2026, 11, 8)).extra["claimable"])

    def test_results_page_matches_detail_page_figures(self):
        with (
            mock.patch("judicial_deposits.core_cache.is_synced", return_value=True),
            mock.patch("judicial_deposits.views.core_cache.is_synced", return_value=True),
            mock.patch("judicial_deposits.party_search.search_party", return_value=self.result),
            mock.patch(
                "judicial_deposits.party_search.latest_published_period", return_value="2026-2"
            ),
            mock.patch(
                "judicial_deposits.party_search.published_periods",
                return_value=["2025-1", "2026-2"],
            ),
            mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)),
        ):
            results = self.client.get("/resultados/?nit=890300279").content.decode()
            detail = self.client.get("/depositos-judiciales/resultado/?nit=890300279")
        self.assertIn('<span class="rcard-now-v mono">$ 500</span>', results)
        self.assertIn('<strong class="mono">2</strong> depósitos', results)
        self.assertIn('hasta el <strong class="mono">17/11/2026</strong>', results)
        self.assertContains(detail, "Publicación vigente · 2026-2")
        self.assertContains(detail, "$ 500")
        self.assertContains(detail, "17/11/2026")


class SourceDeclaredNameTests(TestCase):
    def test_most_frequent_spelling_wins_whatever_the_row_order(self):
        names = ["OCCIDENTE   BANCO DE", "BANCO DE OCCIDENTE", "BANCO  DE OCCIDENTE"]
        for ordering in (names, list(reversed(names))):
            result = PartySearchResult(
                document_number="890300279",
                party_name=None,
                document_type=None,
                rues_active=None,
                deposits=[_deposit("2018-1", i, name=name) for i, name in enumerate(ordering)],
            )
            self.assertEqual(result.source_declared_name, "BANCO DE OCCIDENTE")

    def test_name_written_twice_counts_as_the_single_spelling(self):
        # 2023-2 states names like this; the doubled form must not win the vote.
        names = ["BANCO FINANDINA SA BANCO FINANDINA SA"] * 3 + ["BANCO FINANDINA SA"]
        names += ["BANCO FINANDINA X"] * 2
        result = PartySearchResult(
            document_number="860051894",
            party_name=None,
            document_type=None,
            rues_active=None,
            deposits=[_deposit("2023-2", i, name=name) for i, name in enumerate(names)],
        )
        self.assertEqual(result.source_declared_name, "BANCO FINANDINA SA")

    def test_collapse_doubled_leaves_other_names_alone(self):
        self.assertEqual(party_search._collapse_doubled("FINANDINA FINANDINA"), "FINANDINA")
        self.assertEqual(party_search._collapse_doubled("BANCO DE BOGOTA"), "BANCO DE BOGOTA")
        self.assertEqual(party_search._collapse_doubled("SA SA BANCO"), "SA SA BANCO")


DETAIL_URL = "/depositos-judiciales/resultado/?nit=890300279"
NBSP = "\u00a0"


def _comparison(period, value, count):
    """A comparison chart summary; no-break spaces keep "valor +12,3 %" whole."""
    return f"Frente a {period}: valor{NBSP}{value}{NBSP}%, depósitos{NBSP}{count}{NBSP}%"


OPEN_WINDOW_NOTE = "ni confirma que siga disponible."
PERIODS = ["2017-1", "2025-1", "2025-2", "2026-2"]


def _result(deposits):
    return PartySearchResult(
        document_number="890300279",
        party_name="ACME SAS",
        document_type="legal_entity",
        rues_active=True,
        deposits=deposits,
    )


class DetailPageTests(TestCase):
    """The detail page (D29, D30, D31): its two scopes, their states, the
    masked tables, the one call to action, the services and the page
    chrome, against a mocked party (no core cache needed)."""

    def setUp(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        self.result = _result(
            [_deposit("2025-1", 1_000_000), _deposit("2026-2", 200), _deposit("2026-2", 300)]
        )

    def _patches(self, today, latest_period):
        return [
            mock.patch("judicial_deposits.views.core_cache.is_synced", return_value=True),
            mock.patch("judicial_deposits.party_search.search_party", return_value=self.result),
            mock.patch(
                "judicial_deposits.party_search.latest_published_period",
                return_value=latest_period,
            ),
            mock.patch("judicial_deposits.party_search.published_periods", return_value=PERIODS),
            mock.patch("django.utils.timezone.localdate", return_value=today),
        ]

    def _request(
        self, method="get", url=DETAIL_URL, today=date(2026, 11, 8), latest="2026-2", **kwargs
    ):
        patches = self._patches(today, latest)
        for patch in patches:
            patch.start()
        try:
            return getattr(self.client, method)(url, **kwargs)
        finally:
            for patch in patches:
                patch.stop()

    @staticmethod
    def _between(html, start, end):
        return html[html.index(start) : html.index(end)]

    def _with_preview_deposits(self, extra=0):
        def deposit(amount, number, account, day, role="plaintiff"):
            return Deposit(
                claim_id=f"c{number}",
                court_office="680014303000-OFICINA EJECU CIVIL MPAL BUCARAMANGA",
                amount_cop=amount,
                constituted_on=date(2023, 11, day),
                procedural_role=role,
                period="2026-2",
                source="judicial_deposits",
                source_declared_name=None,
                court_account=account,
                deposit_no=number,
                city="Bucaramanga",
            )

        deposits = [
            deposit(36_161_788, "460010001838272", "680012041802", 17),
            deposit(33_168_013, "460010001858260", "680012041803", 19),
            deposit(1_000, "460010001999999", "680012041804", 20, role="defendant"),
        ]
        deposits += [
            deposit(10 + i, f"4600100020000{i:02d}", "680012041805", 21) for i in range(extra)
        ]
        self.result = _result(deposits)

    # The two scopes

    def test_two_scopes_behind_tabs(self):
        html = self._request().content.decode()
        tabs = self._between(html, 'class="jdr-scope-tabs"', 'id="jdr-scope-current"')
        self.assertIn(
            'Publicación vigente<span class="jdr-scope-sep"> · </span>'
            '<span class="jdr-scope-period">2026-2</span>',
            tabs,
        )
        self.assertIn("Plazo abierto", tabs)
        self.assertIn("$ 500", tabs)
        self.assertIn("2 depósitos · 1 despacho", tabs)
        self.assertIn(
            'Publicaciones anteriores<span class="jdr-scope-sep"> · </span>'
            '<span class="jdr-scope-period">2025-1</span>',
            tabs,
        )
        self.assertIn("Plazos vencidos", tabs)
        self.assertIn("$ 1.000.000", tabs)
        # Without JavaScript both panels show, each under its own heading.
        self.assertIn('class="jdr-scope-heading serif"', html)
        self.assertNotIn("data-jdr-initial", html)
        self.assertLess(html.index('id="jdr-scope-current"'), html.index('id="jdr-scope-history"'))
        self.assertContains(response=self._request(), text="detail_tabs.js")

    def test_the_latest_publication_opens_first_whatever_its_window(self):
        for kwargs in (
            {"today": date(2026, 11, 18)},
            {"today": date(2026, 11, 18), "latest": "2027-1"},
        ):
            html = self._request(**kwargs).content.decode()
            for prefix in ("jdr-tab-scope-", "jdr-scope-"):
                self.assertLess(
                    html.index(f'id="{prefix}current"'), html.index(f'id="{prefix}history"')
                )
            self.assertNotIn("data-jdr-initial", html)

    def test_opening_a_publication_starts_on_the_history_scope(self):
        html = self._request(url=DETAIL_URL + "&pub=2025-1").content.decode()
        self.assertIn('data-jdr-tabs data-jdr-initial="1"', html)

    def test_claimable_state(self):
        response = self._request()
        html = response.content.decode()
        current = self._between(html, 'id="jdr-scope-current"', 'id="jdr-scope-history"')
        self.assertIn("Valor total publicado", current)
        self.assertIn("6 <small>de 20 días hábiles</small>", current)
        self.assertEqual(current.count('<span class="is-elapsed"></span>'), 14)
        self.assertIn('Hasta el <strong class="mono">17/11/2026</strong>', current)
        self.assertIn('No aparecía en <span class="jdr-nowrap">2025-2</span>', current)
        self.assertIn(OPEN_WINDOW_NOTE, current)
        self.assertNotIn("No hay depósitos que se puedan reclamar hoy", current)
        self.assertNotContains(response, "No aparece en la publicación vigente")
        # The approved contact (D29, D30, D31) and nothing more: no form, no fees.
        for commercial in (
            "Quiero recuperarlo",
            "Honorarios",
            "gestionamos el cobro",
            'method="post"',
            "<dialog",
        ):
            self.assertNotContains(response, commercial)
        self.assertEqual(self._request("post").status_code, 200)

    def test_expired_state(self):
        response = self._request(today=date(2026, 11, 18))
        html = response.content.decode()
        current = self._between(html, 'id="jdr-scope-current"', 'id="jdr-guide-title"')
        self.assertIn('jdr-tag--closed">Plazo vencido<', current)
        self.assertIn("No hay depósitos que se puedan reclamar hoy.", current)
        self.assertIn("El plazo de reclamo de 2026-2 ya venció", current)
        self.assertIn('<span class="jdr-kpi-v">Vencido</span>', current)
        self.assertNotIn("días hábiles", current)
        # The "no confirma" caveat is about an open window only.
        self.assertNotIn(OPEN_WINDOW_NOTE, current)
        # No call to action without an open window.
        self.assertNotContains(response, "Solicitar detalle y verificación")

    def test_expired_latest_publication_is_never_called_vigente(self):
        response = self._request(today=date(2026, 11, 18))
        html = response.content.decode()
        self.assertIn(
            'Última publicación<span class="jdr-scope-sep"> · </span>'
            '<span class="jdr-scope-period">2026-2</span>',
            html,
        )
        self.assertIn("Ver última publicación", html)
        self.assertIn("Última publicación · 2026-2", html)
        self.assertNotIn("vigente", html)

    def test_absent_from_latest_publication_state(self):
        response = self._request(today=date(2026, 11, 18), latest="2027-1")
        html = response.content.decode()
        # 2027-1 has no open window: «última», never «vigente».
        self.assertContains(response, "No aparece en la última publicación (2027-1)")
        self.assertNotContains(response, "vigente")
        self.assertLess(
            html.index("No aparece en la última publicación"), html.index('id="jdr-scope-current"')
        )
        current = self._between(html, 'id="jdr-scope-current"', 'id="jdr-guide-title"')
        self.assertIn("Última publicación en la que aparece · 2026-2", current)
        self.assertIn('jdr-tag--closed">Plazo vencido<', current)
        self.assertIn('jdr-kpi-v mono">$ 500<', current)
        self.assertIn("No hay depósitos que se puedan reclamar hoy.", current)
        self.assertNotIn("Solicitar detalle y verificación", html)

    def test_present_in_latest_publication_has_no_last_appearance_scope(self):
        self.assertNotContains(self._request(), "Última publicación en la que aparece ·")

    # The preview of the latest publication

    def test_open_window_shows_masked_preview(self):
        self._with_preview_deposits()
        response = self._request()
        html = response.content.decode()
        self.assertContains(response, "Depósitos publicados en 2026-2")
        # The readable row: largest deposit, court and amount in clear.
        self.assertContains(response, "Oficina Ejecu Civil Mpal Bucaramanga")
        self.assertContains(response, "$ 36.161.788")
        self.assertContains(response, "46001••••••••••")
        self.assertContains(response, "6800••••••••")
        # Constitution date: only the year.
        self.assertContains(response, "••/••/2023")
        self.assertNotContains(response, "17/11/2023")
        # The faded rows keep only the amount's first two digits (D30), and
        # every row its procedural role.
        self.assertContains(response, "$ 33.•••.•••")
        self.assertIn('class="jdr-fade-1"', html)
        self.assertIn('class="jdr-fade-2"', html)
        self.assertIn('<span class="jdr-roletag">Demandado</span>', html)
        # Nothing real of any row's numbers, nor the faded rows' amounts,
        # reaches the page.
        for secret in (
            "460010001838272",
            "460010001858260",
            "680012041802",
            "680012041803",
            "33.168.013",
        ):
            self.assertNotIn(secret, html)
        # Three deposits, all shown: no placeholder row, nothing left to announce.
        self.assertNotContains(response, "más por")
        self.assertNotIn('class="jdr-ghost"', html)
        # The full report is asked for on the contact page (D50).
        self.assertContains(response, 'informe=1">Solicitar informe completo', count=1)
        self.assertContains(response, 'id="servicios"', count=1)

    def test_more_deposits_fade_into_a_placeholder_row(self):
        self._with_preview_deposits(extra=2)
        response = self._request()
        html = response.content.decode()
        self.assertNotContains(response, "de mayor valor")
        self.assertContains(response, "2 depósitos más</strong> por $ 21")
        ghost = html[html.index('class="jdr-ghost"') :]
        ghost = ghost[: ghost.index("</tr>")]
        # Pure shape: no data in the placeholder row.
        self.assertIn('aria-hidden="true"', ghost)
        self.assertNotIn("$", ghost)
        self.assertNotIn("•", ghost)

    def test_natural_person_tables_are_fully_masked(self):
        self._with_preview_deposits()
        self.result = dataclasses.replace(self.result, document_type="natural_person")
        html = self._request().content.decode()
        # Total and role figures: two digits in clear.
        self.assertIn('jdr-kpi-v mono">$ 69.•••.•••<', html)
        self.assertIn('2 depósitos · <span class="jdr-nowrap">$ 69.•••.•••</span>', html)
        self.assertNotIn("69.330.801", html)
        table = html[html.index('class="jdr-table"') :]
        table = table[: table.index("</table>")]
        for clear in ("Oficina", "Bucaramanga", "36.161.788", "Demandante", "Demandado"):
            self.assertNotIn(clear, table)
        self.assertIn("$ 36.•••.•••", table)
        self.assertIn("Of••••••••••••", table)
        self.assertIn("Bu••••••••••••", table)
        self.assertIn("46001••••••••••", table)
        self.assertIn("••/••/2023", table)

    def test_claiming_directly_comes_before_the_services(self):
        html = self._request().content.decode()
        claim = html[html.index('id="reclamar"') : html.index('id="servicios"')]
        self.assertIn("Siempre puede reclamar directamente y sin costo", claim)
        self.assertIn("https://www.ramajudicial.gov.co/", claim)
        # Its contact is the services', right below (D51).
        self.assertNotIn("/contacto/", claim)

    def test_closed_window_keeps_the_masked_preview_and_its_button(self):
        self._with_preview_deposits(extra=2)
        open_html = self._request().content.decode()
        response = self._request(today=date(2026, 11, 18))
        html = response.content.decode()
        # The same rows, masked by the same rules (D49)...
        def rows(page):
            start = page.index("<tbody>", page.index("jdr-preview-title"))
            return page[start : page.index("</tbody>", start)]

        self.assertEqual(rows(html), rows(open_html))
        # ...marked as closed, with the same button (D50).
        title = html[html.index('id="jdr-preview-title"') :].split("</h2>")[0]
        self.assertIn("Plazo vencido", title)
        self.assertNotIn("Vigente", title)
        for page in (open_html, html):
            self.assertEqual(page.count("Solicitar informe completo"), 1)
        self.assertIn("No hay depósitos que se puedan reclamar hoy", html)
        self.assertNotContains(response, "Solicitar detalle y verificación")
        # First appearance: no history; the report and the services' contact.
        self.assertContains(response, 'class="btn btn-primary" href="/contacto/?nit=', count=2)

    # The one call to action, the reading guide and the services

    def test_one_contact_in_the_services_after_the_reading_guide(self):
        self._with_preview_deposits()
        response = self._request()
        html = response.content.decode()
        # Even with the window open, the only contact is the services' own
        # (no history here): the separate verification band was removed (D31).
        self.assertNotContains(response, "Solicitar detalle y verificación")
        self.assertNotContains(response, "¿Cuáles de estos depósitos le corresponden?")
        self.assertContains(response, 'hallazgos=1"><svg', count=1)
        self.assertNotContains(response, "wa.me/")
        guide = html.index('id="jdr-guide-title"')
        services = html.index('id="services-title"')
        self.assertLess(html.index('id="jdr-scope-current"'), guide)
        self.assertLess(guide, services)
        # Last, before the footer: a search for another number on this same
        # radar — back to this page, like the landing's hero (D32) — empty,
        # without the hint.
        again = html[html.index('id="search-again-title"') :]
        self.assertLess(services, html.index('id="search-again-title"'))
        self.assertIn('action="/depositos-judiciales/resultado/"', again)
        self.assertNotIn('method="get" action="/resultados/"', again)
        self.assertIn("figura en algún depósito judicial", again)
        # A scope selector over the same field: this radar, selected, or every
        # radar (/resultados/) — never a second search box.
        self.assertIn('data-search-scope="search-again-form"', again)
        self.assertIn('id="search-again-form"', again)
        self.assertIn('value="radar" checked data-action="/depositos-judiciales/resultado/"', again)
        self.assertIn('value="all" data-action="/resultados/"', again)
        self.assertIn("<span>Depósitos judiciales</span>", again)
        self.assertIn("<span>Todo en Amud</span>", again)
        self.assertEqual(html.count('name="nit"'), 1)
        self.assertIn('value=""', again)
        self.assertNotIn("dígito de verificación", again)
        self.assertNotContains(response, "Según la publicación")
        # Removed on purpose (D31): the sticky bar, the three steps, the
        # bottom search banner, the channel name and any promise of the full list.
        for removed in (
            "jdr-sticky",
            "Qué sigue después de esta consulta",
            "¿Desea consultar otro número?",
            "Por WhatsApp",
            "listado completo",
            "Listado completo",
            "detalle completo",
            "se muestran parcialmente",
        ):
            self.assertNotContains(response, removed)

    def test_layers_after_the_results(self):
        """D45: after the results, Amud's four layers in place of the old
        services list, with the page's one contact and «Conozca Amud»."""
        response = self._request()
        html = response.content.decode()
        section = html.split('id="servicios"')[1].split("</section>")[0]
        self.assertIn("Cuatro capas de una misma operación", section)
        positions = [
            section.index(f"<h3>{layer}</h3>")
            for layer in ("Monitoreo", "Identificación", "Análisis", "Gestión")
        ]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('href="/nosotros/">Conozca Amud', section)
        # Monitoring is never sold as automated or real-time (no such system).
        for overclaim in ("automátic", "tiempo real", "alertas"):
            self.assertNotIn(overclaim, section)
        # One contact, to the contact page (D47).
        self.assertContains(response, ">Conversar con Amud</span>", count=1)
        self.assertIn(
            'href="/contacto/?nit=890300279&amp;tipo=nit&amp;radar=depositos-judiciales'
            '&amp;hallazgos=1"',
            section,
        )
        # Shown whoever was searched (the search serves everyone for now).
        self.result = dataclasses.replace(self.result, document_type="natural_person")
        self.assertContains(self._request(), 'id="services-title"')

    def test_reading_guide(self):
        response = self._request()
        # It ends with the way to the radar's landing (D32).
        self.assertContains(response, '<a class="jdr-guide-more" href="/depositos-judiciales/">')
        self.assertContains(
            response,
            "<strong>Más sobre los depósitos judiciales, sus plazos y cómo reclamarlos</strong>",
        )
        for term in ("Valor publicado", "Demandante y demandado", "Plazo de reclamo", "Fuente"):
            self.assertContains(response, f"<h3>{term}</h3>")
        self.assertContains(response, "(Ley 1743 de 2014)")

    # The previous publications

    def _with_long_history(self):
        def deposit(period, amount, city="BOGOTA", role="plaintiff", account="110012041014"):
            return Deposit(
                claim_id=f"{period}-{amount}",
                court_office="110012041014 Juz 014 Civil Municipal Bogota",
                amount_cop=amount,
                constituted_on=date(2015, 7, 31),
                procedural_role=role,
                period=period,
                source="judicial_deposits",
                source_declared_name=None,
                court_account=account,
                deposit_no=f"4001000050{amount:05d}",
                city=city,
            )

        deposits = [deposit("2026-2", 99_999)]
        deposits += [deposit("2025-2", 10_000 + i) for i in range(23)]
        deposits += [deposit("2025-1", 500, city="PEREIRA", role="defendant")]
        deposits += [deposit("2017-1", 700, account=None)]
        self.result = _result(deposits)

    def test_previous_publications_list_and_sample(self):
        self._with_long_history()
        html = self._request().content.decode()
        history_html = html[html.index('id="jdr-scope-history"') :]
        # Totals leave out the latest publication.
        self.assertIn('jdr-kpi-v mono">25<', history_html)
        self.assertIn("De 2017-1 a 2025-2", history_html)
        self.assertIn("Valor más alto en una publicación", history_html)
        # The most recent publications (up to three) are listed with their totals...
        for period in ("2025-2", "2025-1", "2017-1"):
            self.assertIn(f'jdr-pub-period">{period}<', history_html)
        # ... the court count blank where the source has no judicial account.
        self.assertIn(">s. d.<", history_html)
        self.assertIn("la publicación 2017-1 no incluye la cuenta judicial", history_html)
        # The most recent previous publication opens by default: its three
        # largest deposits, fading out, then a placeholder row and what is left.
        self.assertEqual(history_html.count('<span class="jdr-roletag">Demandante</span>'), 3)
        self.assertIn('class="jdr-fade-1"', history_html)
        self.assertIn('class="jdr-ghost"', history_html)
        self.assertIn("20 depósitos más</strong> por $ 200.190", history_html)
        self.assertIn("3 de 23", history_html)
        # «Consultar el histórico», once, goes to the contact page (D47); no
        # promise of what it delivers.
        self.assertEqual(history_html.count("Consultar el histórico"), 1)
        self.assertIn('hallazgos=1">Consultar el histórico', history_html)
        # Each scope tab says it opens: «Ver …» on the other one, «Detalles» on the selected one.
        self.assertIn('jdr-scope-go-off">Ver publicaciones anteriores', html)
        self.assertEqual(html.count('jdr-scope-go-on">Detalles'), 2)
        self.assertNotIn("publicaciones%20anteriores", html)
        self.assertNotIn("wa.me/", html)
        self.assertNotIn("de mayor valor", history_html)
        self.assertNotIn("análisis de su evolución", html)
        self.assertNotIn("Le enviamos", html)
        self.assertIn("pub=ninguna", history_html)
        # Closing it keeps everything closed.
        html = self._request(url=DETAIL_URL + "&pub=ninguna").content.decode()
        self.assertIn('jdr-pub-period">2025-2<', html)
        self.assertNotIn("jdr-pub-detail", html)

        html = self._request(url=DETAIL_URL + "&pub=2025-2").content.decode()
        self.assertIn("Bogotá D.C.", html)
        self.assertIn("40010••••••••••", html)
        self.assertIn("1100••••••••", html)
        self.assertIn("••/••/2015", html)
        self.assertNotIn("31/07/2015", html)
        # Never a full deposit number or judicial account.
        self.assertNotIn("110012041014", html)
        self.assertNotIn("400100005010000", html)

    def test_only_the_three_most_recent_publications_are_listed(self):
        self._with_long_history()
        html = self._request().content.decode()
        self.assertIn("pub=2025-1", html)
        self.assertIn("pub=2017-1", html)
        # Nothing older: the list just ends.
        self.assertNotIn("jdr-pub-ghost", html)
        # A fourth, older publication is not listed (nor counted), though it
        # still adds up in the history's indicators; a placeholder row that
        # fades out says the list goes on.
        self.result = dataclasses.replace(
            self.result, deposits=self.result.deposits + [_deposit("2016-1", 800)]
        )
        html = self._request().content.decode()
        self.assertNotIn('jdr-pub-period">2016-1<', html)
        self.assertNotIn("pub=2016-1", html)
        self.assertNotIn("publicaciones más", html)
        self.assertIn('jdr-kpi-v mono">26<', html)
        ghost = html[html.index('class="jdr-ghost jdr-pub-ghost"') :]
        ghost = ghost[: ghost.index("</tr>")]
        self.assertIn('aria-hidden="true"', ghost)
        self.assertNotIn("2016", ghost)
        self.assertNotIn("$", ghost)
        # Even when asked for.
        html = self._request(url=DETAIL_URL + "&pub=2016-1").content.decode()
        self.assertNotIn("jdr-pub-detail", html)

    def test_natural_person_publication_values_are_masked(self):
        self._with_long_history()
        self.result = dataclasses.replace(self.result, document_type="natural_person")
        html = self._request(url=DETAIL_URL + "&pub=ninguna").content.decode()
        pubs = html.split('class="jdr-pubs-table"')[1].split("</table>")[0]
        self.assertIn("$ 23•.•••", pubs)
        self.assertNotIn("230.253", pubs)

    def _with_chart_deposits(self, document_type):
        deposits = [
            _deposit("2026-2", 1_234_567 + i, court_account="110012041014") for i in range(12)
        ] + [_deposit("2025-1", 2_345_678 + i, court_account="680012041802") for i in range(12)]
        self.result = dataclasses.replace(_result(deposits), document_type=document_type)

    def test_natural_person_charts_mask_amounts(self):
        self._with_chart_deposits("natural_person")
        html = self._request().content.decode()
        self.assertIn("Por departamento", html)
        # Group totals and chart totals keep only their first two digits.
        self.assertIn("$ 14.•••.•••", html)  # 2026-2: 12 × ~1,23 M
        self.assertIn("$ 28.•••.•••", html)  # 2025-1: 12 × ~2,35 M
        for digits in ("1.234.5", "2.345.6", "14.814", "28.148", "43.0", "$1,2 M", "$14,8 M"):
            self.assertNotIn(digits, html)

    def test_unclassified_cedula_shaped_number_is_masked(self):
        self._with_chart_deposits(None)
        self.result = dataclasses.replace(self.result, document_number="52255017")
        html = self._request(url=DETAIL_URL.split("?")[0] + "?nit=52255017").content.decode()
        self.assertIn("$ 14.•••.•••", html)
        for digits in ("1.234.5", "14.814", "28.148"):
            self.assertNotIn(digits, html)

    def test_unclassified_company_shaped_number_is_shown(self):
        self._with_chart_deposits(None)
        self.result = dataclasses.replace(self.result, document_number="890300279")
        self.assertIn("14.814.8", self._request().content.decode())

    def test_legal_entity_charts_keep_amounts(self):
        self._with_chart_deposits("legal_entity")
        html = self._request().content.decode()
        self.assertIn("14.814.8", html)
        self.assertIn('<th scope="col">Valor</th>', html)

    def test_first_appearance_history_is_one_line(self):
        self.result = _result([_deposit("2026-2", 200), _deposit("2026-2", 300)])
        response = self._request()
        html = response.content.decode()
        tabs = self._between(html, 'class="jdr-scope-tabs"', 'id="jdr-scope-current"')
        self.assertIn("Primera vez", tabs)
        history_html = html[html.index('id="jdr-scope-history"') :]
        self.assertIn("Este NIT no aparece en ninguna publicación anterior.", history_html)
        self.assertIn("Sus 2 depósitos se publican por primera vez en 2026-2", history_html)
        self.assertNotIn("Plazos vencidos", history_html)
        self.assertNotContains(response, "Consultar el histórico")

    def test_returning_party_keeps_full_history(self):
        html = self._request().content.decode()
        history_html = html[html.index('id="jdr-scope-history"') :]
        self.assertNotIn("Primera vez", history_html)
        self.assertIn("Plazos vencidos", history_html)

    # Charts

    def test_no_charts_below_the_threshold(self):
        response = self._request()
        self.assertNotContains(response, 'class="jdr-box jdr-chartbox')
        self.assertNotContains(response, "Evolución por publicación")

    def test_charts_from_the_threshold_without_court_names(self):
        self.result = _result(
            [_deposit("2025-1", 1_000 + i, court_office="Juzgado 7 Civil Cali") for i in range(10)]
        )
        response = self._request()
        html = response.content.decode()
        for label in ("Valor", "Depósitos", "Por departamento", "Por rango de valor"):
            self.assertContains(response, f"data-jdr-tab>{label}</button>")
        # 2 distribution tabs for the last publication it appears in, 2
        # evolution measures and 2 distribution tabs in the history, plus
        # the two scopes.
        self.assertEqual(html.count("data-jdr-panel"), 8)
        self.assertContains(response, "Ver datos")
        self.assertContains(response, 'role="img"')
        # The charts never name a court.
        for chart in html.split('class="jdr-box jdr-chartbox')[1:]:
            self.assertNotIn("Juzgado 7", chart[: chart.index("</section>")])
        self.assertContains(response, "10 · $ 10.045")
        # Never the count of publications reviewed.
        self.assertNotContains(response, "Aparece en")

    def _current_with_findings(self, count):
        self.result = _result(
            [_deposit("2025-1", 1_000_000)]
            + [
                _deposit("2026-2", 1_000 + i, court_office="Juzgado 7 Civil Cali")
                for i in range(count)
            ]
        )

    def test_current_publication_charts_below_the_threshold(self):
        self._current_with_findings(9)
        self.assertNotContains(self._request(), 'id="jdr-tabs-current-title"')

    def test_current_distribution_after_the_preview(self):
        self._current_with_findings(10)
        response = self._request()
        html = response.content.decode()
        card = html.index('id="jdr-tabs-current-title"')
        self.assertLess(html.index('id="jdr-preview-title"'), card)
        block = self._between(html, 'id="jdr-tabs-current-title"', 'id="jdr-scope-history"')
        self.assertIn("Distribución · 2026-2", block)
        self.assertLess(block.index(">Por departamento<"), block.index(">Por rango de valor<"))
        # The comparison is an indicator now, not a tab.
        self.assertNotIn("Frente a", block)
        self.assertIn('No aparecía en <span class="jdr-nowrap">2025-2</span>', html)
        self.assertNotIn("is-muted", html[card - 200 : card])
        self.assertNotIn("Juzgado 7", block)
        self.assertEqual(block.count("Total 10 · $ 10.045"), 2)

    def test_current_publication_charts_muted_once_expired(self):
        self._current_with_findings(10)
        response = self._request(today=date(2026, 11, 18))
        self.assertContains(response, 'class="jdr-box jdr-chartbox is-muted"')

    def test_period_change_indicators(self):
        self.result = _result(
            [_deposit("2025-2", 2_000) for _ in range(5)]
            + [_deposit("2026-2", 1_000 + i) for i in range(10)]
        )
        html = self._request().content.decode()
        current = self._between(html, 'id="jdr-scope-current"', 'id="jdr-scope-history"')
        self.assertIn('+0,4 %</strong> frente a <span class="jdr-nowrap">2025-2</span>', current)
        self.assertIn('+100,0 %</strong> frente a <span class="jdr-nowrap">2025-2</span>', current)

    # Chrome

    def test_page_chrome(self):
        response = self._request()
        self.assertContains(response, '<meta name="robots" content="noindex,nofollow">')
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow, noarchive")
        self.assertNotContains(response, 'rel="canonical"')
        self.assertContains(
            response, 'href="/resultados/?nit=890300279">&larr; Resumen de la consulta'
        )
        self.assertNotContains(response, 'class="masthead"')  # removed (D35)
        self.assertContains(response, "ACME SAS</h1>")
        self.assertContains(response, "<dd>Rama Judicial</dd>")
        self.assertContains(response, "<dd>2017-1 a 2026-2</dd>")
        # No search in its header: the nav's «Consultar» goes to the home (D45).
        self.assertNotContains(response, "jdr-search")
        self.assertContains(response, '<a href="/">Consultar</a>')
        # No publication counts, no "semiannual listings".
        for removed in ("semestral", "publicaciones revisadas", " de 4 publicaciones"):
            self.assertNotContains(response, removed)


class InsightsTests(TestCase):
    def _deposits(self):
        accounts = [f"{code}0012003001" for code in DANE_SAMPLE]
        deposits = [
            _deposit(
                "2025-1",
                1_000 * (i + 1),
                court_office="Juz 001 Civil Municipal",
                court_account=account,
            )
            for i, account in enumerate(accounts)
        ]
        deposits += [
            _deposit("2026-2", 500_000, court_office=None, court_account=None),
            _deposit("2026-2", 5_000_000, court_office="Cuenta Judicial Seccional Cali"),
            _deposit(None, 150_000_000, court_office="Juz 002 Laboral Circuito"),
        ]
        return deposits

    def _assert_partition(self, chart, deposits):
        self.assertEqual(chart.total_count, len(deposits))
        self.assertEqual(chart.total_amount_cop, sum(d.amount_cop for d in deposits))

    def test_every_chart_adds_up_to_the_history_totals(self):
        deposits = self._deposits()
        charts = insights.history_charts(deposits, PERIODS, "2026-2")
        self.assertEqual(len(charts), 3)
        for chart in charts:
            self._assert_partition(chart, deposits)

    def test_history_and_current_charts_share_one_order(self):
        deposits = self._deposits()
        history = [c.slug for c in insights.history_charts(deposits, PERIODS, "2026-2")]
        current_charts = insights.current_publication_charts(deposits, PERIODS, "2025-1")
        current = [c.slug for c in current_charts]
        # Time first, then department, then amount range — in both blocks.
        self.assertEqual(history, ["period", "department", "amount-range"])
        self.assertEqual(current, ["previous-period", "department", "amount-range"])

    def test_comparison_chart_has_no_total(self):
        chart = insights.by_previous_period(self._deposits(), PERIODS, "2026-2")
        self.assertFalse(chart.has_total)
        self.assertTrue(insights.by_department(self._deposits()).has_total)

    def test_period_chart_keeps_empty_publications(self):
        chart = insights.by_period(self._deposits(), PERIODS, "2026-2")
        self.assertEqual([bar.label for bar in chart.bars], [*PERIODS, "Sin dato"])
        self.assertEqual([bar.count for bar in chart.bars], [0, 12, 0, 2, 1])
        self.assertEqual([bar.label for bar in chart.bars if bar.highlight], ["2026-2"])
        self.assertEqual(chart.summary, "Aparece en 2 de 4 publicaciones")

    def test_threshold(self):
        self.assertIsNone(insights.history_charts(self._deposits()[:9], PERIODS, "2026-2"))
        self.assertIsNotNone(insights.history_charts(self._deposits()[:10], PERIODS, "2026-2"))
        with override_settings(JD_CHARTS_MIN_FINDINGS=20):
            self.assertIsNone(insights.history_charts(self._deposits(), PERIODS, "2026-2"))

    def test_department_top_ten_then_others_then_no_data(self):
        chart = insights.by_department(self._deposits())
        labels = [bar.label for bar in chart.bars]
        self.assertEqual(len(labels), 12)
        self.assertEqual(labels[-2:], ["Otros", "Sin dato"])
        # Ranked by amount: the largest account (last in DANE_SAMPLE) first.
        self.assertEqual(labels[0], "Vichada")
        others = chart.bars[-2]
        self.assertEqual((others.count, others.amount_cop), (2, 3_000))
        no_data = chart.bars[-1]
        self.assertEqual((no_data.count, no_data.amount_cop), (3, 155_500_000))

    def test_current_publication_charts_reuse_the_history_aggregations(self):
        deposits = self._deposits()
        current = [d for d in deposits if d.period == "2025-1"]
        charts = insights.current_publication_charts(deposits, PERIODS, "2025-1")
        self.assertEqual(
            [chart.slug for chart in charts],
            ["previous-period", "department", "amount-range"],
        )
        self.assertEqual(charts[1], insights.by_department(current))
        self.assertEqual(charts[2], insights.by_amount_range(current))
        for chart in charts[1:]:
            self._assert_partition(chart, current)
        # The threshold counts the latest publication, not the whole history.
        self.assertIsNone(insights.current_publication_charts(deposits, PERIODS, "2026-2"))

    def test_previous_period_comparison(self):
        deposits = [_deposit("2025-2", 1_000) for _ in range(4)] + [
            _deposit("2026-2", 1_500),
            _deposit("2026-2", 1_500),
            _deposit("2025-1", 99),
        ]
        chart = insights.by_previous_period(deposits, PERIODS, "2026-2")
        self.assertEqual(
            [(bar.label, bar.count, bar.amount_cop, bar.highlight) for bar in chart.bars],
            [("2025-2", 4, 4_000, False), ("2026-2", 2, 3_000, True)],
        )
        self.assertEqual(chart.summary, _comparison("2025-2", "−25,0", "−50,0"))
        absent = insights.by_previous_period(deposits[4:], PERIODS, "2026-2")
        self.assertEqual(absent.summary, "No aparecía en 2025-2")
        self.assertEqual(absent.bars[0].count, 0)
        self.assertIsNone(insights.by_previous_period(deposits, PERIODS, "2017-1"))

    def test_amount_ranges(self):
        chart = insights.by_amount_range(
            [_deposit("2025-1", amount) for amount in (999_999, 1_000_000, 10_000_000, 100_000_000)]
        )
        self.assertEqual([bar.count for bar in chart.bars], [1, 1, 1, 1])
        self.assertEqual(
            [bar.label for bar in chart.bars], ["< $1M", "$1M–$10M", "$10M–$100M", "≥ $100M"]
        )

    def test_department_classifier(self):
        self.assertEqual(insights.department("110012041004"), "Bogotá D.C.")
        self.assertEqual(insights.department("760012051005"), "Valle del Cauca")
        self.assertEqual(insights.department("460012051005"), "Sin dato")
        self.assertEqual(insights.department(None), "Sin dato")

    def test_short_cop_and_ticks(self):
        self.assertEqual(cop_short(1_234_567_890), "$1,2 mil M")
        self.assertEqual(cop_short(972_197_496), "$972 M")
        self.assertEqual(cop_short(5_000_000), "$5 M")
        self.assertEqual(cop_short(45_500), "$45,5 mil")
        self.assertEqual(axis_ticks(1642), [0, 500, 1000, 1500, 2000])


# DANE codes of 12 distinct departments — the top 10 plus two that fold into
# "Otros" — in increasing amount order (see InsightsTests._deposits).
DANE_SAMPLE = ["05", "08", "11", "13", "15", "17", "18", "19", "20", "23", "25", "99"]


class CorpusStatsTests(TestCase):
    SLICES = [
        corpus_stats.Slice("2019", "11", "< $1M", 3, 900_000),
        corpus_stats.Slice("2018", "05", "$1M–$10M", 2, 5_000_000),
        corpus_stats.Slice("2018", None, "≥ $100M", 1, 200_000_000),
        corpus_stats.Slice(None, "46", "< $1M", 4, 100_000),
        corpus_stats.Slice("2019", "11", "Sin dato", 1, 0),
    ]

    def test_every_chart_partitions_the_corpus(self):
        charts = corpus_stats.charts(self.SLICES)
        self.assertEqual(
            [chart.slug for chart in charts],
            ["year-count", "year-amount", "department", "amount-range"],
        )
        for chart in charts:
            self.assertEqual((chart.total_count, chart.total_amount_cop), (11, 206_000_000))

    def test_years_ascend_and_missing_data_closes_every_list(self):
        year_count, year_amount, department, amount_range = corpus_stats.charts(self.SLICES)
        self.assertEqual([bar.label for bar in year_count.bars], ["2018", "2019", "Sin dato"])
        self.assertEqual(year_count.bars, year_amount.bars)
        self.assertEqual((year_count.measure, year_amount.measure), ("count", "amount"))
        # Unknown DANE code ("46") and no court account both fall to "Sin dato".
        self.assertEqual(
            [(bar.label, bar.count) for bar in department.bars],
            [("Antioquia", 2), ("Bogotá D.C.", 4), ("Sin dato", 5)],
        )
        self.assertEqual(
            [bar.label for bar in amount_range.bars],
            [label for label, _, _ in insights.AMOUNT_RANGES] + ["Sin dato"],
        )

    def test_amount_range_sql_matches_python_classifier(self):
        case, params = corpus_stats._amount_range_sql()
        con = duckdb.connect()
        for amount in (-5, 0, 999_999, 1_000_000, 9_999_999, 10_000_000, 100_000_000, 10**12, None):
            (label,) = con.execute(
                f"SELECT {case} FROM (SELECT ?::BIGINT AS amount_cop) c", [*params, amount]
            ).fetchone()
            expected = "Sin dato" if amount is None else insights.amount_range(amount)
            self.assertEqual(label, expected, amount)


class FakeS3:
    """Just the calls `core_cache.sync` makes, over an in-memory bucket."""

    def __init__(self, objects):
        self.objects = objects  # key -> (etag, bytes)
        self.downloads = []

    def head_object(self, Bucket, Key):
        return {"ETag": self.objects[Key][0]}

    def get_paginator(self, _name):
        objects = self.objects

        class Paginator:
            def paginate(self, Bucket, Prefix):
                yield {
                    "Contents": [
                        {"Key": key, "ETag": etag}
                        for key, (etag, _) in objects.items()
                        if key.startswith(Prefix)
                    ]
                }

        return Paginator()

    def download_file(self, bucket, key, filename):
        self.downloads.append(key)
        Path(filename).write_bytes(self.objects[key][1])


class IncrementalSyncTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.s3 = FakeS3(
            {
                core_cache.core_key(table): ('"v1"', table.encode())
                for table in core_cache.CORE_TABLES
            }
            | {core_cache.ENRICHMENT_PREFIX + "batch1.parquet": ('"e1"', b"e1")}
        )

    def _sync(self):
        with (
            override_settings(CORE_CACHE_DIR=self.cache, CLAIMS_ENGINE_BUCKET="bucket"),
            mock.patch("boto3.client", return_value=self.s3),
        ):
            return core_cache.sync()

    def test_unchanged_objects_are_not_downloaded_again(self):
        self.assertEqual(self._sync(), len(core_cache.CORE_TABLES) + 1)
        self.s3.downloads.clear()
        self.assertEqual(self._sync(), 0)
        self.assertEqual(self.s3.downloads, [])

    def test_only_changed_objects_are_downloaded(self):
        self._sync()
        self.s3.downloads.clear()
        claim_key = core_cache.core_key("claim")
        self.s3.objects[claim_key] = ('"v2"', b"claim v2")
        self.assertEqual(self._sync(), 1)
        self.assertEqual(self.s3.downloads, [claim_key])
        self.assertEqual((self.cache / "claim.parquet").read_bytes(), b"claim v2")

    def test_removed_enrichment_batch_is_dropped(self):
        self._sync()
        del self.s3.objects[core_cache.ENRICHMENT_PREFIX + "batch1.parquet"]
        self._sync()
        self.assertEqual(list((self.cache / "enrichment").iterdir()), [])


class SyncCommandTests(TestCase):
    def _run(self, *args):
        with (
            mock.patch.object(core_cache, "sync", return_value=0),
            mock.patch.object(corpus_stats, "write_slices", return_value=1) as write_slices,
        ):
            call_command("sync_core_cache", *args, stdout=io.StringIO())
        return write_slices

    def test_hourly_sync_never_computes_statistics(self):
        # Next to the web workers it ran the 1 GB instance out of memory.
        self._run().assert_not_called()

    def test_startup_sync_computes_statistics(self):
        self._run("--corpus-stats").assert_called_once()


@skipUnless(core_cache.is_synced(), "local core cache not synced")
class RealCacheTests(TestCase):
    """Acceptance figures against the real local cache."""

    def test_search_flags_first_appearance(self):
        # 901256684 appears only in the latest publication; 860051894 in all.
        self.assertTrue(radar.search("901256684").extra["first_appearance"])
        self.assertFalse(radar.search("860051894").extra["first_appearance"])

    def test_published_periods_skip_publications_without_deposits(self):
        # 2017-1 is in core/file but excluded from claim identity: listing it
        # would show every party a false zero in the per-publication chart.
        periods = party_search.published_periods()
        self.assertNotIn("2017-1", periods)
        self.assertEqual(periods[0], "2018-1")

    def test_landing_statistics_add_up_to_the_corpus_total(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats_file = Path(tmp) / "corpus_stats.json"
            latest_file = Path(tmp) / "latest_publication.json"
            with (
                mock.patch.object(corpus_stats, "stats_path", return_value=stats_file),
                mock.patch.object(corpus_stats, "latest_path", return_value=latest_file),
            ):
                self.assertGreater(corpus_stats.write_slices(), 0)
                self.assertEqual(
                    corpus_stats.latest_publication().period,
                    party_search.latest_published_period(),
                )
                response = self.client.get("/depositos-judiciales/")
        html = response.content.decode()
        self.assertLess(html.index('id="plazo"'), html.index('id="estadisticas"'))
        self.assertLess(html.index('id="estadisticas"'), html.index('id="reclamar"'))
        # Two cards of two tabs each; every tab's table totals the corpus.
        self.assertEqual(html.count('class="jdr-box jdr-chartbox'), 2)
        total = cop(party_search.total_claim_amount_cop())
        self.assertEqual(html.count(f'<td class="mono">{total}</td>'), 4)
        self.assertIn(f'<span class="jdl-kpi-v">{total}</span>', html)
        self.assertIn("fue el año de mayor valor identificado", html)
        self.assertIn("del valor identificado.", html)
        # Amounts never wrap away from their "$"; no empty "Sin dato" range.
        self.assertIn("fue el año de mayor valor identificado: $\u00a0", html)
        distribution = html[html.index('id="jdr-tabs-corpus-distribution-title"') :]
        self.assertNotIn('<th scope="row">Sin dato</th><td class="mono">7</td>', distribution)

    def test_890300279_figures(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)):
            response = self.client.get("/resultados/?nit=890300279")
        self.assertContains(response, "7.980 depósitos")
        self.assertContains(response, "$ 3.701.871.805")
        self.assertContains(response, "$ 232.457.445")
        self.assertContains(
            response, 'hasta el <strong class="mono">17/11/2026</strong>, quedan 6 días hábiles'
        )

    def test_890300279_detail_page(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)):
            response = self.client.get(DETAIL_URL)
        html = response.content.decode()
        self.assertLess(html.index('id="jdr-scope-current"'), html.index('id="jdr-scope-history"'))
        current = html[html.index('id="jdr-scope-current"') : html.index('id="jdr-scope-history"')]
        self.assertIn('jdr-kpi-v mono">$ 232.457.445<', current)
        self.assertIn('jdr-kpi-v mono">320<', current)
        # The same 6 business days as /resultados/.
        self.assertIn('Hasta el <strong class="mono">17/11/2026</strong>', current)
        self.assertIn("6 <small>de 20 días hábiles</small>", current)
        # "Publicaciones anteriores" leaves out the latest publication's 320.
        history_html = html[html.index('id="jdr-scope-history"') :]
        self.assertIn('jdr-kpi-v mono">7.660<', history_html)
        self.assertIn('jdr-kpi-v mono">$ 3.469.414.360<', history_html)
        self.assertContains(response, "BANCO DE OCCIDENTE</h1>")
        # Each history distribution's table totals the history; the evolution
        # (latest publication included) totals every publication.
        self.assertEqual(history_html.count('<td class="mono">7.660</td>'), 2)
        self.assertEqual(history_html.count('<td class="mono">$ 3.469.414.360</td>'), 2)
        self.assertEqual(history_html.count('<td class="mono">7.980</td>'), 2)

    def test_890903938_current_publication(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)):
            response = self.client.get("/depositos-judiciales/resultado/?nit=890903938")
        html = response.content.decode()
        current = html[html.index('id="jdr-scope-current"') : html.index('id="jdr-scope-history"')]
        self.assertIn('jdr-kpi-v mono">$ 456.144.596<', current)
        self.assertIn('jdr-kpi-v mono">373<', current)
        self.assertIn(
            '−26,9\u00a0%</strong> frente a <span class="jdr-nowrap">2026-1</span>', current
        )
        self.assertIn(
            '−81,9\u00a0%</strong> frente a <span class="jdr-nowrap">2026-1</span>', current
        )
        self.assertIn("Bogotá D.C. reúne el 40", current)
        self.assertIn("370 depósitos más</strong> por $ 367.188.941", current)
        block = current[current.index('id="jdr-tabs-current-title"') :]
        # Each breakdown's data-table total is the block total.
        self.assertEqual(block.count("Total 373 · $ 456.144.596"), 2)
        self.assertIn("el 38\u00a0% del valor publicado", block)
        self.assertIn("Como demandante", current)
        self.assertIn("Como demandado", current)


class PreviewTests(TestCase):
    def _deposit(self, amount, number="460010001838272", account="680012041802"):
        return _deposit("2026-2", amount, court_account=account)

    def test_mask_digits(self):
        self.assertEqual(preview.mask_digits("460010001838272", 5), "46001••••••••••")
        self.assertEqual(preview.mask_digits(None, 5), "—")

    def test_court_display_name(self):
        self.assertEqual(
            preview.court_display_name("253074004003-JUZ 003 PENAL MUNICIPAL GIRARDOT"),
            "Juz 003 Penal Municipal Girardot",
        )
        self.assertEqual(
            preview.court_display_name("8 Juz 008 Civil Circuito de Medellin"),
            "Juz 008 Civil Circuito de Medellin",
        )
        self.assertEqual(preview.court_display_name(None), "Despacho sin nombre")

    def test_single_deposit_has_no_faded_rows_and_is_masked(self):
        built = preview.build_preview([self._deposit(19_063_828)])
        self.assertEqual(built.faded, [])
        self.assertEqual(built.remaining_count, 0)
        # The lone row is the whole finding: court and city masked, the
        # amount kept (a legal entity's); a natural person's amount masked too.
        self.assertEqual(built.visible.amount, "$ 19.063.828")
        masked = preview.build_preview([self._deposit(19_063_828)], masked=True)
        self.assertEqual(masked.visible.amount, "$ 19.•••.•••")
        self.assertTrue(built.visible.court.endswith("••••"))
        self.assertTrue(built.visible.city == "—" or built.visible.city.endswith("••••"))

    def test_two_faded_rows_with_two_digits(self):
        built = preview.build_preview([self._deposit(amount * 1_000_000) for amount in range(1, 7)])
        self.assertEqual(built.visible.amount, "$ 6.000.000")
        # The next two, amounts cut to two digits (D30); the rest is counted.
        self.assertEqual([row.amount for row in built.faded], ["$ 5.0••.•••", "$ 4.0••.•••"])
        self.assertEqual(built.shown_count, 3)
        self.assertEqual(built.remaining_count, 3)
        self.assertEqual(built.remaining_amount_cop, 6_000_000)


class HistoryListTests(TestCase):
    def test_publication_sample_is_the_three_largest(self):
        deposits = [_deposit("2025-1", amount) for amount in range(1, 26)]
        sample = history.publication_sample(deposits, "2025-1")
        # Exactly what the first scope's preview shows of them (D50).
        self.assertEqual(sample, preview.build_preview(deposits))
        self.assertEqual((sample.shown_count, sample.remaining_count), (3, 22))
        small = history.publication_sample(deposits[:2], "2025-1")
        self.assertEqual((small.shown_count, small.remaining_count), (2, 0))

    def test_court_code_followed_by_court_number(self):
        self.assertEqual(
            preview.court_display_name("410014189005-005 MUN PEQ CAU COM MUL NEIVA"),
            "005 Mun Peq Cau Com Mul Neiva",
        )

    def test_city_display_name(self):
        for raw in ("Bogota", "BOGOTA", "Bogotá, D.C.", "Bogotá D.C"):
            self.assertEqual(preview.city_display_name(raw), "Bogotá D.C.")
        self.assertEqual(preview.city_display_name("PEREIRA"), "Pereira")
        self.assertEqual(preview.city_display_name("Florencia."), "Florencia")
