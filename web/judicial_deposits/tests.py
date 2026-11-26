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
        self.assertContains(response, '<h1 class="serif jd-title">Depósitos judiciales</h1>')
        for section_id in ("transparencia", "preguntas"):
            self.assertContains(response, f'id="{section_id}"')
        self.assertNotContains(response, 'id="por-que-amud"')
        self.assertNotContains(response, 'id="como-funciona"')
        self.assertContains(response, 'href="/#buscar" class="btn btn-primary btn-lg"')
        # No search form here: every "Consultar" button goes to the home search.
        self.assertNotContains(response, 'action="/resultados/"')
        self.assertNotContains(response, 'href="#consultar"')
        # The product demo is always labelled as fictitious data.
        self.assertContains(response, '<span class="jd-demo-badge mono">Demostración</span>')
        self.assertContains(response, 'aria-label="Demostración de resultados con datos ficticios"')
        self.assertNotContains(response, "pequeña comisión")
        self.assertNotContains(response, "RESULTADO DE SU CONSULTA")
        # Structured data matches what the page shows: the service and its trail.
        self.assertContains(response, '"@type": "Service"')
        self.assertContains(response, "BreadcrumbList")
        self.assertContains(response, "títulos judiciales")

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
            mock.patch(
                "judicial_deposits.views.party_search.total_observation_count",
                return_value=1_234_567,
            ),
        ):
            response = self.client.get("/depositos-judiciales/resultado/?nit=900.123.456")
        self.assertContains(response, "No encontramos depósitos para este número")
        self.assertContains(response, "Número consultado <strong>900123456</strong>")
        self.assertContains(response, "Revisamos las <strong>2 publicaciones</strong>")
        self.assertContains(response, "1.234.567 depósitos")
        self.assertContains(response, "Antes de descartarlo")
        # A new search right there, and no contact: there is no finding (D29).
        self.assertContains(response, 'action="/resultados/" method="get"')
        self.assertNotContains(response, "wa.me")
        self.assertNotContains(response, "¿Desea consultar otro número?")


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
        self.assertIn("2 · $ 500", results)
        self.assertIn("Hasta el 17/11/2026", results)
        self.assertContains(detail, "Última publicación · 2026-2")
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
OPEN_WINDOW_NOTE = "No confirma que el dinero le corresponda ni que siga disponible."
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
    """The detail page's three latest-publication states, its layout and
    the page chrome, against a mocked party (no core cache needed)."""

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

    def _with_preview_deposits(self):
        def deposit(amount, number, account, day):
            return Deposit(
                claim_id=f"c{number}",
                court_office="680014303000-OFICINA EJECU CIVIL MPAL BUCARAMANGA",
                amount_cop=amount,
                constituted_on=date(2023, 11, day),
                procedural_role="plaintiff",
                period="2026-2",
                source="judicial_deposits",
                source_declared_name=None,
                court_account=account,
                deposit_no=number,
                city="Bucaramanga",
            )

        self.result = _result(
            [
                deposit(36_161_788, "460010001838272", "680012041802", 17),
                deposit(33_168_013, "460010001858260", "680012041803", 19),
                deposit(1_000, "460010001999999", "680012041804", 20),
            ]
        )

    def test_open_window_shows_masked_preview_and_contact(self):
        self._with_preview_deposits()
        response = self._request()
        html = response.content.decode()
        self.assertContains(response, "Depósitos de la publicación")
        # The readable row: largest deposit, court and amount in clear.
        self.assertContains(response, "Oficina Ejecu Civil Mpal Bucaramanga")
        self.assertContains(response, "$ 36.161.788")
        self.assertContains(response, "46001••••••••••")
        self.assertContains(response, "6800••••••••")
        # Constitution date: only the year.
        self.assertContains(response, "••/••/2023")
        self.assertNotContains(response, "17/11/2023")
        # The faded rows keep only the amount's first two digits (D30).
        self.assertContains(response, "$ 33.•••.•••")
        self.assertIn('class="jdr-fade-1"', html)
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
        # Three deposits, all shown: nothing left to announce.
        self.assertNotContains(response, "más por")
        self.assertContains(
            response,
            "Le enviamos el detalle de todos y verificamos cuáles podrían corresponderle.",
        )
        # The call to action: beside the lead block, under the preview, in the
        # phone-only block and the phone-only sticky bar — one WhatsApp link.
        self.assertContains(response, "Solicitar detalle y verificación")
        self.assertContains(response, 'href="https://wa.me/573054381677?text=', count=4)
        self.assertContains(response, "consult%C3%A9%20el%20NIT%20890300279")
        self.assertContains(response, "solicitar%20el%20detalle%20y%20la%20verificaci%C3%B3n")
        self.assertContains(response, "Sin formularios ni registro.")
        self.assertContains(response, 'class="jdr-sticky"')
        self.assertContains(response, "detail_tabs.js")

    def test_natural_person_tables_are_fully_masked(self):
        self._with_preview_deposits()
        self.result = dataclasses.replace(self.result, document_type="natural_person")
        html = self._request().content.decode()
        # Total and role figures: two digits in clear.
        self.assertIn('jdr-amount serif mono">$ 69.•••.•••<', html)
        self.assertIn("3 depósitos · $ 69.•••.•••", html)
        self.assertNotIn("69.330.801", html)
        table = html[html.index('class="jdr-table"') :]
        table = table[: table.index("</table>")]
        for clear in ("Oficina", "Bucaramanga", "36.161.788"):
            self.assertNotIn(clear, table)
        self.assertIn("$ 36.•••.•••", table)
        self.assertIn("Of••••••••••••", table)
        self.assertIn("Bu••••••••••••", table)
        self.assertIn("46001••••••••••", table)
        self.assertIn("••/••/2023", table)
        self.assertIn("consult%C3%A9%20la%20c%C3%A9dula%20890300279", html)

    def test_closed_window_has_no_preview(self):
        self._with_preview_deposits()
        response = self._request(today=date(2026, 11, 18))
        self.assertNotContains(response, "Solicitar detalle y verificación")
        self.assertNotContains(response, "jdr-sticky")
        self.assertContains(response, "No hay depósitos que se puedan reclamar hoy")
        # First appearance: no history, so no contact at all.
        self.assertNotContains(response, "wa.me")

    def _with_long_history(self):
        def deposit(period, amount, city="BOGOTA", role="plaintiff"):
            return Deposit(
                claim_id=f"{period}-{amount}",
                court_office="110012041014 Juz 014 Civil Municipal Bogota",
                amount_cop=amount,
                constituted_on=date(2015, 7, 31),
                procedural_role=role,
                period=period,
                source="judicial_deposits",
                source_declared_name=None,
                court_account="110012041014",
                deposit_no=f"4001000050{amount:05d}",
                city=city,
            )

        deposits = [deposit("2026-2", 99_999)]
        deposits += [deposit("2025-2", 10_000 + i) for i in range(23)]
        deposits += [deposit("2025-1", 500, city="PEREIRA", role="defendant")]
        self.result = _result(deposits)

    def test_previous_publications_list_and_sample(self):
        self._with_long_history()
        html = self._request().content.decode()
        history_html = html[html.index('id="jd-history-title"') :]
        # Totals leave out the latest publication.
        self.assertIn('<strong class="mono">24</strong>', history_html)
        self.assertIn("Registros de 2025-1 a 2025-2.", history_html)
        self.assertIn('<strong class="mono">2 de 3</strong>', history_html)
        # The most recent previous publication opens by default: its three
        # largest deposits, fading out, and how many (and how much) are left.
        self.assertIn(">2025-2</a>", history_html)
        self.assertEqual(history_html.count('data-label="Rol">Demandante</td>'), 3)
        self.assertIn('class="jdr-fade-1"', history_html)
        self.assertIn("20 depósitos más por $ 200.190", history_html)
        self.assertIn("3 de 23", history_html)
        # The history's own contact; 24 previous deposits of a legal entity
        # get the analysis line.
        self.assertIn("Consultar el histórico", history_html)
        self.assertIn(
            "informaci%C3%B3n%20sobre%20los%20dep%C3%B3sitos%20de%20publicaciones%20anteriores",
            history_html,
        )
        self.assertIn("un análisis de su evolución, juzgados y montos", history_html)
        self.assertIn("pub=ninguna", history_html)
        # Closing it keeps everything closed.
        html = self._request(url=DETAIL_URL + "&pub=ninguna").content.decode()
        self.assertIn(">2025-2</a>", html)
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

    def test_natural_person_publication_values_are_masked(self):
        self._with_long_history()
        self.result = dataclasses.replace(self.result, document_type="natural_person")
        html = self._request(url=DETAIL_URL + "&pub=ninguna").content.decode()
        pubs = html.split('class="jdr-pubs-table"')[1].split("</table>")[0]
        self.assertIn("$ 23•.•••", pubs)
        self.assertNotIn("230.253", pubs)
        # Never an analysis of a natural person's history.
        self.assertNotIn("análisis de su evolución", html)
        self.assertIn("Le enviamos todos los depósitos de estas publicaciones.", html)

    def test_first_appearance_history_is_one_line(self):
        self.result = _result([_deposit("2026-2", 200), _deposit("2026-2", 300)])
        html = self._request().content.decode()
        history = html[html.index('id="jd-history-title"') :]
        self.assertIn("Primera vez", history)
        self.assertIn("Este NIT no aparece en ninguna publicación anterior.", history)
        self.assertIn("Sus 2 depósitos se publican por primera vez en 2026-2", history)
        self.assertNotIn("Plazos vencidos", history)
        self.assertNotIn("Consultar el histórico", html)

    def test_returning_party_keeps_full_history(self):
        html = self._request().content.decode()
        history = html[html.index('id="jd-history-title"') :]
        self.assertNotIn("Primera vez", history)
        self.assertIn("Plazos vencidos", history)

    def test_claimable_state(self):
        response = self._request()
        html = response.content.decode()
        self.assertLess(
            html.index("Última publicación · 2026-2"), html.index("Publicaciones anteriores")
        )
        self.assertContains(
            response, 'Plazo de reclamo hasta el <strong class="mono">17/11/2026</strong>'
        )
        self.assertContains(response, "Quedan 6 de 20 días hábiles")
        self.assertEqual(html.count('<span class="is-elapsed"></span>'), 14)
        self.assertContains(response, "jdr-tag--open")
        self.assertNotContains(response, "No aparece en la publicación vigente")
        self.assertContains(response, OPEN_WINDOW_NOTE)
        self.assertContains(response, "DEPÓSITOS JUDICIALES SUSCEPTIBLES DE PRESCRIPCIÓN")
        self.assertContains(response, "Qué sigue después de esta consulta")
        # The approved contact (D29, D30) and nothing more: no form, no fees.
        for commercial in (
            "Quiero recuperarlo",
            "Honorarios",
            "gestionamos el cobro",
            'method="post"',
            "<dialog",
        ):
            self.assertNotContains(response, commercial)
        self.assertEqual(self._request("post").status_code, 200)
        self.assertContains(response, "no podemos confirmar si se reclamaron a tiempo")

    def test_expired_state(self):
        response = self._request(today=date(2026, 11, 18))
        self.assertContains(response, 'jdr-tag--closed">Plazo vencido<')
        self.assertContains(
            response, 'Plazo de reclamo vencido el <strong class="mono">17/11/2026</strong>'
        )
        self.assertNotContains(response, "días hábiles")
        # The "no confirma" caveat is about an open window only.
        self.assertNotContains(response, OPEN_WINDOW_NOTE)
        self.assertContains(response, "El plazo de reclamo de 2026-2 ya venció")

    def test_absent_from_latest_publication_state(self):
        response = self._request(today=date(2026, 11, 18), latest="2027-1")
        html = response.content.decode()
        self.assertContains(response, "No aparece en la publicación vigente (2027-1)")
        # Then the last publication it does appear in, then the history.
        last = html.index("Última publicación en la que aparece · 2026-2")
        self.assertLess(html.index("No aparece en la publicación vigente"), last)
        self.assertLess(last, html.index("Publicaciones anteriores"))
        last_block = html[last : html.index("Publicaciones anteriores")]
        self.assertIn('jdr-tag--closed">Plazo vencido<', last_block)
        self.assertIn('jdr-amount serif mono">$ 500<', last_block)
        self.assertIn("2 depósitos", last_block)
        self.assertIn("Plazo de reclamo vencido el", last_block)
        self.assertIn("Como demandante", last_block)
        self.assertIn("No hay depósitos que se puedan reclamar hoy", last_block)
        self.assertIn("Este número no aparece en la publicación vigente.", last_block)
        self.assertIn("Consultar el histórico", last_block)
        self.assertNotIn("Solicitar detalle y verificación", html)

    def test_last_appearance_charts_and_wording(self):
        self.result = _result(
            [_deposit("2025-2", 2_000) for _ in range(5)]
            + [_deposit("2026-2", 1_000 + i) for i in range(10)]
        )
        response = self._request(today=date(2026, 11, 18), latest="2027-1")
        html = response.content.decode()
        block = html[
            html.index('id="jdr-tabs-current-title"') : html.index('id="jd-history-title"')
        ]
        self.assertIn("Análisis de la publicación", block)
        self.assertIn('<span class="jdr-nowrap">2026-2</span>', block)
        self.assertIn("Frente a 2025-2", block)
        self.assertIn(_comparison("2025-2", "+0,4", "+100,0") + ".", block)
        self.assertNotIn("(vigente)", block)
        # A closed window greys its bars.
        self.assertIn('class="jdr-panel is-muted"', html)

    def test_present_in_latest_publication_has_no_last_appearance_block(self):
        self.assertNotContains(self._request(), "Última publicación en la que aparece ·")

    def test_page_chrome(self):
        response = self._request()
        self.assertContains(response, '<meta name="robots" content="noindex,nofollow">')
        self.assertContains(response, 'href="/resultados/?nit=890300279">&larr; Volver al resumen')
        self.assertContains(response, 'class="btn btn-primary jd-again-btn">Nueva consulta')
        self.assertContains(response, 'class="masthead"')
        self.assertContains(response, 'ACME SAS</h1>')
        # The "Fuente: … · periodo" line was removed from this page on purpose.
        self.assertNotContains(response, "· periodo 2026-2")

    def test_no_charts_below_the_threshold(self):
        response = self._request()
        self.assertNotContains(response, "data-jdr-tabs")
        self.assertNotContains(response, "Evolución por publicación")

    def test_charts_from_the_threshold_without_court_names(self):
        self.result = _result(
            [_deposit("2025-1", 1_000 + i, court_office="Juzgado 7 Civil Cali") for i in range(10)]
        )
        response = self._request()
        html = response.content.decode()
        for label in ("Evolución", "Por departamento", "Por rango de valor", "Frente a 2017-1"):
            self.assertContains(response, f"data-jdr-tab>{label}</button>")
        # The history covers the publications before the latest one: 3 of PERIODS.
        self.assertContains(response, "Aparece en 1 de 3 publicaciones")
        # 3 tabs for the last publication it appears in (2025-1: it isn't in
        # the latest one) + 3 in the history; all open without JavaScript.
        self.assertEqual(html.count("data-jdr-panel"), 6)
        self.assertNotIn('<details class="jd-chart jd-chart--', html)
        self.assertContains(response, "Ver datos")
        self.assertContains(response, 'role="img"')
        # The charts never name a court (the opened publication's rows do).
        hero_start = html.index('id="jdr-tabs-current-title"')
        hero_tabs = html[hero_start : html.index('id="jd-history-title"')]
        history_start = html.index('id="jdr-tabs-history-title"')
        history_tabs = html[history_start : html.index("jdr-hist-cta")]
        self.assertNotIn("Juzgado 7", hero_tabs)
        self.assertNotIn("Juzgado 7", history_tabs)
        self.assertContains(response, "10 · $ 10.045")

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
        response = self._request()
        self.assertNotContains(response, 'id="jdr-tabs-current-title"')

    def test_current_publication_charts_after_the_preview(self):
        self._current_with_findings(10)
        response = self._request()
        html = response.content.decode()
        tabs = html.index('id="jdr-tabs-current-title"')
        self.assertLess(html.index('id="jdr-preview-title"'), tabs)
        self.assertLess(tabs, html.index("Publicaciones anteriores"))
        block = html[tabs : html.index('id="jd-history-title"')]
        # The publication's own breakdowns first, then the comparison.
        self.assertLess(block.index(">Por departamento<"), block.index(">Por rango de valor<"))
        self.assertLess(block.index(">Por rango de valor<"), block.index(">Frente a 2025-2<"))
        self.assertIn("No aparecía en 2025-2.", block)
        self.assertNotIn("is-muted", block)
        # The charts never name a court; only the deposit preview's readable row does.
        self.assertNotIn("Juzgado 7", block)
        # Department and amount range total the block: 10 · $ 10.045. The
        # comparison sets two publications side by side, so it has no total.
        self.assertEqual(block.count("Total 10 · $ 10.045"), 2)
        # Role split for the latest publication only (the history adds 1.000.000).
        self.assertLess(html.index("10 depósitos · $ 10.045"), tabs)

    def test_current_publication_charts_muted_once_expired(self):
        self._current_with_findings(10)
        response = self._request(today=date(2026, 11, 18))
        self.assertContains(response, 'class="jdr-panel is-muted"')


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
            with mock.patch.object(corpus_stats, "stats_path", return_value=stats_file):
                self.assertGreater(corpus_stats.write_slices(), 0)
                response = self.client.get("/depositos-judiciales/")
        html = response.content.decode()
        self.assertNotIn('class="proof"', html)
        self.assertLess(html.index("Registros encontrados"), html.index('id="estadisticas"'))
        self.assertLess(html.index('id="estadisticas"'), html.index('id="demostracion"'))
        self.assertEqual(html.count('<details class="jd-chart jd-chart--'), 4)
        # Only the first chart starts open; the rest are collapsed.
        self.assertEqual(html.count('<details class="jd-chart jd-chart--vertical" open>'), 1)
        self.assertEqual(html.count("open>"), 1)
        total = cop(party_search.total_claim_amount_cop())
        self.assertEqual(html.count(f'<td class="mono">{total}</td>'), 4)

    def test_890300279_figures(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)):
            response = self.client.get("/resultados/?nit=890300279")
        self.assertContains(response, "7.980 · $ 3.701.871.805")
        self.assertContains(response, "320 · $ 232.457.445")
        self.assertContains(
            response,
            "Hasta el 17/11/2026 "
            '<span class="results-deadline-left">(quedan 6 días hábiles)</span>',
        )

    def test_890300279_detail_page(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)):
            response = self.client.get(DETAIL_URL)
        html = response.content.decode()
        self.assertLess(
            html.index("Última publicación · 2026-2"), html.index("Publicaciones anteriores")
        )
        self.assertContains(response, 'jdr-amount serif mono">$ 232.457.445<')
        self.assertContains(response, '<strong class="mono">320 depósitos</strong>')
        # The same 6 business days as /resultados/.
        self.assertContains(
            response, 'Plazo de reclamo hasta el <strong class="mono">17/11/2026</strong>'
        )
        self.assertContains(response, "Quedan 6 de 20 días hábiles")
        # "Publicaciones anteriores" leaves out the latest publication's 320.
        self.assertContains(response, '<strong class="mono">7.660</strong>')
        self.assertContains(response, '<strong class="mono">$ 3.469.414.360</strong>')
        self.assertContains(response, "BANCO DE OCCIDENTE</h1>")
        # Every history chart's table totals the history.
        self.assertEqual(html.count('<td class="mono">7.660</td>'), 3)
        self.assertEqual(html.count('<td class="mono">$ 3.469.414.360</td>'), 3)

    def test_890903938_current_publication_charts(self):
        ClaimWindow.objects.create(
            period="2026-2", opens_on=date(2026, 10, 19), closes_on=date(2026, 11, 17)
        )
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 11, 8)):
            response = self.client.get("/depositos-judiciales/resultado/?nit=890903938")
        html = response.content.decode()
        self.assertContains(response, 'jdr-amount serif mono">$ 456.144.596<')
        self.assertContains(response, '<strong class="mono">373 depósitos</strong>')
        self.assertContains(response, "370 depósitos más por $ 367.188.941")
        start = html.index('id="jdr-tabs-current-title"')
        block = html[start : html.index('id="jd-history-title"')]
        # Each breakdown's data-table total is the block total.
        self.assertEqual(block.count("Total 373 · $ 456.144.596"), 2)
        # ... plus the comparison chart's 2026-2 row.
        self.assertEqual(block.count('<td class="mono">373</td>'), 3)
        self.assertEqual(block.count('<td class="mono">$ 456.144.596</td>'), 3)
        self.assertIn(_comparison("2026-1", "−26,9", "−81,9"), block)
        self.assertIn("el 38\u00a0% del valor publicado", block)
        self.assertIn("Como demandante", html)
        self.assertIn("Como demandado", html)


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
        built = preview.build_preview(
            [self._deposit(amount * 1_000_000) for amount in range(1, 7)]
        )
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
        self.assertEqual([row.amount_cop for row in sample], [25, 24, 23])
        small = history.publication_sample(deposits[:2], "2025-1")
        self.assertEqual(len(small), 2)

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
