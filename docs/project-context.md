# Claims engine — project context

Background, definitions and decision log. Referenced from `CLAUDE.md`.
Last updated: 2026-12-27.

---

## 1. Objective

Build a **claims engine**: a system that detects money already belonging to an
identifiable beneficiary — a liquid claim with a determinable amount and legal basis —
by cross-referencing Colombian public data sources, and lets third parties act on
those findings.

The underlying thesis (30 ideas across three families) is that in these cases the
bottleneck is not legal but **informational**: the money exists, the legal basis is
clear, and nobody knows it is there.

**MVP scope:** judicial deposits only.

---

## 2. Legal context

Law 1743 of 2014 (arts. 4 and 5, amending arts. 192A and 192B of Law 270 of 1996),
regulated by Acuerdo PCSJA21-11731 of 2021.

| Concept | Rule |
|---|---|
| Unclaimed deposits | Prescribe **2 years** after final termination of the case |
| Labor-case deposits | Prescribe after **3 years** |
| Special-condition deposits | More than **10 years** since constitution |
| Beneficiary of prescription | The Nation – Rama Judicial, Fondo para la Modernización, Descongestión y Bienestar de la Administración de Justicia |
| Prior publication | Once, in a national newspaper and on the entity's website |
| Claim window | **20 business days** from publication, before the court that heard the case |
| Origin of the list | Judges report semiannually to the Consejo Superior de la Judicatura |

**Key implication:** the semiannual file is not a list of "deposits about to expire."
It is the **eviction notice** — the last 20 business days of the asset's life.

> Pending validation with Colombian counsel: the exact claim procedure, who may sign
> the request for release, and the edge cases around deposits belonging to public
> entities and labor deposits constituted extrajudicially.

---

## 3. The data source

Two possible detection paths: (1) scraping the case-lookup portal, and (2) the file
the Rama Judicial publishes twice a year. **The MVP uses path 2.**

### Current state

History loaded in S3 under
`amud-technologies/raw/judicial-branch/expiring-deposits/`, one folder per semester
starting at `2017-1`.

### Observed schema — Phase 0 findings across the full history (2017-1..2026-1)

Phase 0 profiled all 17 real publications in S3 (`.xlsb`, `.xlsx`, and `.xlsm` across
different periods — the format itself isn't stable either). Full column × file matrix:
`docs/phase0_schema_matrix.csv`. Tooling: `claims-engine profile-s3-prefix`.

The 2026-1 schema below is only the *current* shape, not the historical one:

`No. Depósito` · `Despacho Judicial` · `Cuenta Judicial` · `Identificación Demandante` ·
`Identificación Demandado` · `Valor` · `Fecha Constitución` · `Seccional` ·
`Departamento` · `Ciudad`

**What actually varies across periods:**

- **Column names drift every single period.** No two files share identical headers —
  synonyms, abbreviations, and reordering throughout (e.g. `Valor` vs `Valor Depósito`
  vs `Valor del Depósito`).
- **2017-1 is a structural outlier, not a smaller version of the current schema.** It
  carries `NUMERO DE RADICADO DEL PROCESO` (the case number) and both parties' names
  (`NOMBRE DEMANTANDE`, `NOMBRE DEMANDADO`) — fields absent from every file since. The
  "names and radicado are missing from this source" framing below only holds from
  2018 onward.
- **2018-1 has real data corruption:** 494 rows where the deposit number is a corrupted
  huge float (~7.6×10²²) instead of an integer. Confirms the `Valor`-style parsing
  fragility isn't limited to currency fields.
- **2023-1 unexpectedly drops a column** (11 → 10) relative to the periods immediately
  before and after it.
- The schema only settles into something close to the current 10-column shape from
  around 2024-1 onward.

**Multi-sheet workbooks exist, and the meaningful data is not always on the first
sheet:**

- **2018-2** has two sheets: `Hoja1` (24 rows, a pre-aggregated summary — count and
  total value per city) and `Publicar` (154,451 rows, the real per-deposit detail).
  Reading only the first sheet silently returns the wrong, tiny result.
- **2017-1** has two large sheets, not one: `D J EN CONDICION ESPECIAL` (117,691 rows)
  and `D J NO RECLAMADOS` (115,247 rows) — see the classification finding below.

### Reading of the schema

**It carries more than the statute requires publishing.** `Valor` is present, so
prioritization is possible, and both parties' national IDs are present, so the entity
spine comes almost for free. This is a matching problem, not an enrichment problem.

**What is missing from the 2018-onward files, and what it costs:**

- **Names.** Present in 2017-1, absent since. Irrelevant for NIT (RUES resolves it); a
  hard barrier for cédula — and that barrier pushes toward the correct model for
  natural persons.
- **Case number (`radicado`).** Present in 2017-1, absent since. Counsel will have to
  reconstruct the case file to submit a claim for anything post-2017. This is the
  hidden per-case cost and must be measured on real cases.
- **Case termination date.** The 2/3-year clock cannot be computed from the file.
  `Fecha Constitución` does allow identifying special-condition deposits.
- **Classification** between "unclaimed" and "special condition." Resolved for 2017-1
  (see below) — still open for every period since, where there is only one sheet and
  no column carries it either.

### Structural ambiguity

The file states who the **parties** are, not who the **money** belongs to. A deposit
may belong to the plaintiff (payment of a judgment), to the defendant (auction
surplus, excess, lifted attachment) or to a third party. No column distinguishes them.

Consequence for any future pitch: the honest framing is "your NIT appears in N active
deposits; we verify which ones are yours," never "this money is yours."

---

## 4. Glossary

| Term | Definition |
|---|---|
| **Claim** (`acreencia`) | Money already belonging to an identifiable beneficiary, with an amount and a legal basis. The conceptual unit of the engine; a judicial deposit is just one type |
| **Radar** | A detection pipeline over one public source. Implements the shared contract: discover, capture, normalize, report health |
| **Procedural role** | What the source asserts: plaintiff, defendant. A **fact** |
| **Economic role** | Who is creditor and who is debtor. An **inference**, with probability and rule |
| **File** (`archivo`) | The published object. A fact about the world. Carries the `period` |
| **Capture** | One processing run over a file. A fact about the system. Reprocessing = a new capture over the same file |
| **Period** | The publication semester. An attribute of the file, never of the claim — one period may have several files |
| **Observation** | One claim seen in one capture. Fine grain, append-only. The full lifecycle derives from this |
| **Despacho** | The court office. Identified by `cuenta judicial`, not by name |
| **Cuenta judicial** | The Banco Agrario account number belonging to a court office. Numeric and stable across publications |
| **Radicado** | The case number. Present only in the 2017-1 publication for this source — every file since omits it. Modeled as `claim.case_number`, nullable |
| **RUES** | Registro Único Empresarial y Social — Colombia's business registry, queried by `document_number`. Its `Categoria` field (persona natural / persona jurídica) is the authoritative source for `party.document_type` (D26), replacing the earlier DIAN check-digit guess |

---

## 5. Decision log

### Scope

- **D01.** Current focus is storage and enrichment. Commercial exploitation is
  deferred. *(Narrowed by D29, 2026-11-22 — one inbound call to action on the
  web.)*
- **D02.** Everything is stored, but initial work targets **legal entities**, both as
  plaintiff and as defendant.
- **D03.** Only case types and court offices where it is near-certain the plaintiff is
  the creditor are considered. *(Weakest decision in this list — see §8.1.)*
- **D04.** The 2017–2025 history is not a prospect list — that money has prescribed —
  but **ground truth** for market sizing, measuring claim rates, and calibrating rules.
- **D29.** (2026-11-22) First commercial surface, deliberately narrow. While the
  latest publication's claim window is open, the radar detail page shows a
  deposit preview — the largest deposit's row readable (court, city, date,
  amount; deposit number and judicial account masked to their first digits),
  up to three more rows faded out — and a single «Contactar» link to WhatsApp
  whose message names the number consulted. Why: the money is in executing
  the claim (verification, reconstructing the case, filing), not in exclusive
  access to public data — the site's own transparency copy says so — and a
  visible row both proves the finding is real and gives a reason to talk.
  Constraints: faded rows are masked **server-side** (`preview.py`), never
  real values hidden by CSS; the counterparty is never shown; no form and
  nothing stored — the visitor starts the conversation, so this stays inbound
  and compatible with D24's self-lookup pattern (no outbound contact). Not
  approved: a «Reclamar» button on `/resultados/`, lead forms, fee copy.
  Open: whether a court can locate a deposit by the party's ID alone — if it
  needs the deposit number, masking it conditions the right to claim on
  contacting AMUD; revisit with counsel. Also open: who answers WhatsApp and
  how fast while a window is running.
  *(Extended 2026-11-23:* the "Publicaciones anteriores" list on the same
  page lists only the three most recent previous publications (fading out);
  an opened one shows only its five largest deposits (fading out, masked the
  same way). The older publications are a count followed by the same
  «Contactar» link — shown whatever the window state, since those
  publications' windows have closed. Same constraints: no form, nothing
  stored.)
  *(Extended 2026-11-24, natural persons:* on `/resultados/` and the detail
  page, a party RUES classifies as `natural_person` gets its name cut to two
  letters per word («JU••• PÉ•••»), every amount cut to its first two digits
  («$ 36.•••.•••») and every deposit-table cell masked (court and city to two
  letters), all server-side. A legal entity with a single current deposit gets
  that row's court and city masked too (its amount stays). Unclassified parties
  are not masked: most companies are still unclassified *(reversed by D40)*. Charts still show
  amounts.) *(Amended 2026-12-12:* a natural person's charts mask every
  amount they print — bar labels, tooltips, «Ver datos» table and its
  total — to the first two digits («$ 2.3••.•••»), server-side, since an
  exact chart total undid the masked figures.)
- **D30.** (2026-11-25) Detail-page redesign for conversion, reviewed and
  approved on a design canvas before any code. Extends D29; nothing stored, no
  form, no fee copy, `/resultados/` unchanged. What changed:
  - **Lead block.** The published value leads (with "Valor total publicado",
    never "su dinero"), the procedural-role split as a bar, and the claim
    window as 20 business-day segments. Beside it, while the window is open,
    an action panel: «¿Cuáles de estos depósitos le corresponden?», what the
    visitor gets (full detail, verification of which could be theirs,
    management of the claim *if they decide to hire it*) and one button,
    «Solicitar detalle y verificación» (replaces «Contactar»; same WhatsApp
    link, message now asks for detail and verification). On phones the
    panel moves after the preview, merged with the three steps, plus a sticky
    bar (figure, days left, «Solicitar verificación»). With no window open
    the panel becomes a neutral «No hay depósitos que se puedan reclamar
    hoy» notice with the history's contact.
  - **Preview.** The three largest deposits: the first readable, the next
    two faded with court and city masked and the **amount cut to its first
    two digits** (was fully masked), then «N depósitos más por $ X» for the
    rest and the same call to action. Natural persons: unchanged (every cell
    masked).
  - **«Qué sigue después de esta consulta».** Identificamos (done) →
    Verificamos → Gestionamos el reclamo, si decide contratarnos. First time
    the site describes the claim-management service; no prices.
  - **Charts** as tabs under the preview, each opening with one sentence read
    off its own aggregation (`insights.chart_tabs`), same threshold.
  - **History.** Stats row, the three most recent publications with **three**
    deposits each (was five), fading only when more exist, its own tabs, and
    one closing contact «Consultar el histórico». For a legal entity or an
    unclassified number with 10+ previous deposits the copy promises «un
    análisis de su evolución, juzgados y montos»; never for a natural person
    (a wealth profile, Law 1581). Still open: define what that analysis
    delivers before it is promised in production.
  - **No match.** What was searched and how much was reviewed, a new search
    in place, and what to check before ruling it out. No contact (no finding).
  Considered and **not** approved: a «diagnóstico histórico» offer, a
  personalized-investigation contact on the no-match page, and alerts when a
  number appears in a future publication (would store data — a separate
  decision under Law 1581).

- **D31.** (2026-11-27) Detail page as a consultation tool, plus a services
  section. Redesigns D30's layout; reviewed and approved on a design canvas
  before any code. Brief: the data leads, not commercial messages — sober,
  dense, the call to action discreet and once. What changed:
  - **Two scopes behind tabs.** «Publicación vigente» and «Publicaciones
    anteriores», each tab already showing its value and status (plazo
    abierto / plazos vencidos), so the open window and the closed history
    never read as one total. Each scope: indicators (value, deposits,
    courts, claim window — the comparison with the previous publication is
    now the value/deposit indicators' subtitle, not a chart tab), the
    procedural-role split, and full-width cards.
  - **Preview.** Same masking as D30, plus a «Rol» column (masked for a
    natural person). Rows fade out and, when there are more deposits, a
    data-free placeholder row fades after them, so the table reads as the
    start of a longer list. No copy explains the masking (the dots show it).
  - **History.** The three most recent previous publications listed with
    their totals, each opening to three deposits (D29's limit, unchanged),
    then — when older ones exist — a data-free placeholder row that fades
    out, like the deposit tables';
    the older ones are neither listed nor counted (the user removed the
    «N publicaciones más» line along with every publication count) — they
    stay in the indicators, the evolution chart and «Consultar el
    histórico». Courts «s. d.» where a listed publication has no judicial
    account (2018-1, 2018-2). Evolution chart over every publication, the latest
    highlighted, by value or by deposit count.
  - **Removed.** The three steps («Qué sigue»), the mobile duplicate block,
    the sticky bar, the bottom «¿Desea consultar otro número?» banner (no
    search on this page at all — the nav keeps its «Consultar gratis»), every
    count of publications reviewed (also on the no-match page), the words
    «listados semestrales», and «Por WhatsApp» under the button.
  - **No promise of the full list.** Every «listado completo» / «detalle
    completo» / «le enviamos» copy is gone, and so is D30's promised
    «análisis de su evolución, juzgados y montos» — closing D30's open
    question by not promising it.
  - **No separate verification call to action.** D30's «Solicitar detalle y
    verificación» panel (with its «¿Cuáles de estos depósitos le
    corresponden?» heading) is removed: it competed with the services
    section, which already offers verification and recovery. The page's
    contacts are «Conversar con Amud», once, in the services, and the
    history's «Consultar el histórico», once, under the publications list —
    at most two WhatsApp links instead of five. The open-window preview's
    footer carries «Verificar estos depósitos ↓», an anchor down to the
    services (`#servicios`), not a link out.
  - **Two backgrounds.** The result sits on the page ground (grey, white
    cards); the services are a full-width white band of their own above the
    footer, so the company presentation never reads as part of the result.
  - **Services section** (`home/_services.html`), last, after the results:
    «Identificamos dinero. Facilitamos su recuperación.» and four
    capabilities — identification of deposits, structured judicial
    information, follow-up of judicial processes, management of recovery.
    Institutional, no cards, icons, prices or figures; one outlined
    «Conversar con Amud» link to WhatsApp whose message names the number
    consulted and asks about the services (added at the user's request,
    shown on every result, whatever the window state). Follow-up reads as
    monitoring («Monitoreamos periódicamente procesos y actuaciones
    judiciales…») — a service, never described as automatic, real-time or with alerts, since no
    automated monitoring system exists; item 04 names «la verificación de titularidad».
    Audience: anyone. The copy first spoke to «empresas y organizaciones»;
    the user then had «entidad», «organización» and «empresas» removed so
    it reads as open to any person, company or institution. The search
    itself still serves every number, natural persons included (D28) —
    limiting it is a future decision, not this one — and the section shows
    on every result.
  Not changed: `/resultados/`, the masking rules, nothing stored, no form.
  Still open (from D29): who answers WhatsApp and how fast while a window
  is running; whether the services' item 02/03 can be delivered to a client
  today.
  *(Amended 2026-11-28, after outside feedback that the scope cards did not
  read as clickable; reviewed on the design canvas first:* each scope tab
  ends in a line that says it opens — «Ver publicaciones anteriores →» /
  «Ver publicación vigente →» on the unselected one, «Detalles ↓» on the
  selected one, which also points down at its panel. «Consultar el
  histórico» is no longer a WhatsApp link: it scrolls down to the services
  like «Verificar estos depósitos ↓», so the page has **one** WhatsApp link,
  «Conversar con Amud». The «Según la publicación(es)» label on the role
  split and the «Los 3 de mayor valor, de N» / «Las 3 más recientes, con
  sus tres depósitos de mayor valor» subtitles are gone. The search returns
  at the bottom, reversing D31's «no search on this page»: a «Consultar otro
  número» band after the services, before the footer — the home search
  form, empty and without its hint, submitting to `/resultados/` so it asks
  every radar rather than only judicial deposits. A single «Nueva
  consulta» button was the alternative considered: one more click to
  the same field.)*
- **D32.** (2026-11-28) Judicial-deposits landing redesign, reviewed on a
  design canvas first (the home redesign drawn on the same canvas is **not**
  approved or built). Same brief as D31: sober, data first, few sections.
  What changed on `/depositos-judiciales/`:
  - **Its own search** in the hero, straight to this radar's detail page —
    whoever searches there already chose judicial deposits. The closing
    search («Consultar un número») is the detail page's own band, with the
    same scope selector (deposits, selected, or «Todo en Amud»). The old «Consultar ahora» sent people to the home to type the
    number there.
  - **The latest publication** beside the search: deposits, courts, value
    and, while its window is open, the 20 business-day segments and the
    closing date; a neutral «Última publicación · Plazo vencido» otherwise.
    Precomputed with the corpus statistics at startup
    (`corpus_stats.latest_publication`), never per request.
  - **«Lo que muestra la consulta»** replaces the fictitious two-window demo
    (it showed the pre-D31 detail page). **«El plazo»**: the legal timeline
    (end of the case → 2/3 years → the court reports → publication and 20
    business days → prescription), citing Ley 1743/2014 and PCSJA21-11731.
  - **Figures**: four indicators (the duplicate «Registros encontrados»
    counter is gone) and two tabbed cards, «Evolución por año» (value,
    deposits) and «Distribución» (department, amount range), each tab
    opening with a sentence read off its own bars.
  - **«Usted puede reclamar directamente»**: «Por su cuenta» (find out you
    appear, identify the case — no radicado since 2018 —, prove the money is
    yours, do it within the window) next to «Con Amud», which shows the
    **same services as the detail page**, read from one place
    (`home/services.py`). The landing's one contact sits there: «Conversar
    con Amud» to WhatsApp, message «Hola, quiero conocer los servicios de
    Amud sobre depósitos judiciales.» (no number: nobody searched yet).
  - **Six questions**; the ones other sections already answer are gone.
  - **Services, on both pages**: the free consultation joins item 02
    («Información estructurada y consulta gratuita»: the published
    information, structured — never a separate analysis), monitoring moves
    last, and each item is one line, on both pages. Order: identification,
    structured information and free consultation, recovery, monitoring.
  - **The detail page's «Consultar otro número»** now stays on this radar
    (back to the detail page, like the landing's hero), no longer
    `/resultados/` — reverses that part of D31's 2026-11-28 amendment. A
    scope selector above the same field — «Depósitos judiciales» (selected)
    or «Todo en Amud» (`/resultados/`) — sets where it goes and its lead:
    one field, two scopes, never two search boxes on one page. Chosen on the
    canvas over a text link under the field (not intuitive), a separate
    strip without a field, and two equal buttons. Its
    «Cómo leer este resultado» ends with a link strip to the landing.
  - **No-match page**, redesigned on the canvas (2026-11-29): the same
    frame as a result — white identity header («Sin depósitos asociados»,
    the number, source and coverage), then on the grey ground a card
    («Este número no aparece en las publicaciones revisadas», reviewed
    range and the latest publication with its window), «Antes de
    descartarlo» (no semesters, «vuelva a consultar más adelante»), the
    link to the landing and the scoped «Consultar otro número». The
    deposit count it used to show is gone (D31: no counts of what was
    reviewed). No services section. *(Amended the same day, at the user's
    request:* one contact under the «Eso no descarta…» note — «Si cree que
    tiene depósitos judiciales o quiere investigarlo más a fondo,
    escríbanos y lo revisamos con usted.» and «Conversar con Amud» to
    WhatsApp, message naming the number and that nothing was found. This
    reverses D30's rejection of a contact on the no-match page; it promises
    a review, never a finding.)*
  Considered and not done: making the services deposit-specific
  (verification, case reconstruction, filing) — the user kept the general
  ones, monitoring included, as part of what Amud does with deposits.
  Still open: the «Por su cuenta» steps describe the claim procedure, which
  §2 says is pending validation with counsel.
- **D33.** (2026-11-29) Home redesign, iterated on a design canvas, after
  deckard.com's structure and voice. Amud reads as a wealth-intelligence
  platform, not as judicial deposits: the only deposit content on the home
  is the radar's own card. Order: hero (H1 «Inteligencia patrimonial para
  encontrar y recuperar dinero y activos ocultos en información dispersa»,
  the search
  to `/resultados/`), «Nuestras soluciones» (the radars list), «Problemas que
  resolvemos» (four general problems, each with Amud's answer, and
  «Consultar ahora», an anchor up to the search), «Sobre Amud» (paragraph,
  «Conocer a Amud» to `/nosotros/`, the four capabilities), «Privacidad y
  confianza» (independent company, Ley 1581, rigor, free), and the closing
  search band. Copy rules the user set: no «fuentes oficiales», no «personas y empresas», no «asociado a un NIT/cédula»
  outside the search field, «difíciles de encontrar» rather than «sin
  reclamar» (and not «invisibles», which overstated it); first person
  («Monitoreamos y consolidamos», «Ayudamos», «desarrollamos»; monitoring
  as a service, never automatic or real-time, per D31). The radar card: what the money is,
  the legal terms, and below them the
  landing's four figures of everything identified to date (the user asked
  for them back; labelled «identificados», never as money available now).
  No latest-publication line on the card (tried, then removed by the user). Borrowed from Deckard's voice but never its claims: no AI,
  real-time or automation (none exists). Not copied, since Amud has none:
  client logos, impact figures, case studies, testimonials,
  certifications. No contact button (Deckard's «Book a demo»): a WhatsApp
  link on the home would be a new commercial call to action, not approved.
  Nav and footer (site-wide) unchanged. Still open: «Estudios de
  inteligencia» promises «análisis especializados» before that service is
  defined.
- **D34.** (2026-11-29) `/resultados/` redesign in the home's language,
  reviewed on the design canvas first. A navy header with the search (fixing
  the compact form overflowing on phones), «Resultados de la consulta», the
  party's name, identification, date and the radars checked. Then
  «Hallazgos por radar»: one card per radar with a finding, drawn by the
  radar's own template — for judicial deposits, what can still be claimed
  first (value, deposits, closing date, business days left), the history
  beside it, the «no confirma» note and «Ver detalle». No match: «Sin
  hallazgos para este número», a card listing each radar checked, «Antes de
  descartarlo» (three general checks). Both end with «Consultar otro
  número». Rule the user set: the shared page never describes one radar —
  a «Cómo leer estos resultados» section was dropped because it explained
  deposits; that deposits is the only radar today is a coincidence. Removed:
  the disabled «Avisarme si aparezco en un próximo listado» button (alerts
  were never built, D30) and «las fuentes que monitoreamos». Unchanged: no
  WhatsApp contact on this page (D29/D31), natural-person masking.
- **D35.** (2026-11-29) Site-wide nav and footer, reviewed on the design
  canvas first. The «DATOS CON PROPÓSITO · COLOMBIA» masthead is gone. Nav:
  logo (the way home; no «Inicio»), «Soluciones» — a hover/focus panel
  listing every active radar with its status and one line, «Ver todas las
  soluciones» to the home's section; on phones the drawer lists the radars
  under it — and «Consultar gratis». «Nosotros» and «Aprenda» are
  footer-only: Nosotros was tried in the nav, then removed by the user, and
  for the articles the user preferred no nav entry to a generic «Blog». Footer: logo, the company description (admin, CompanyProfile)
  and an outlined «Consultar gratis»; columns Soluciones (radars), Compañía
  (Nosotros, Aprenda), Legal (the CMS footer pages other than Nosotros),
  Contacto (email, Colombia); © and the independence line below. Also: on
  `/resultados/` phones, a radar card's «Ver detalle» moves to the end of the
  card.
  *(Footer superseded by D36.)*
- **D36.** (2026-11-30) Footer reduced, with a site-wide WhatsApp contact.
  *(Its CMS-page placements are gone with the pages, D42.)*
  The footer keeps the logo, the company description, «Consultar gratis»
  and the independence line. Columns, in this order and each shown
  only when it has something to list: «Soluciones», every active radar's
  landing, «Compañía» (below), «Recursos», and «Contacto», read from CompanyProfile — email (mailto), phone and address, each with an icon and
  shown only when filled. The phone opens WhatsApp (wa.me to the profile's
  number, message «Hola, quiero conocer los servicios de Amud.»), at the
  user's request. This is a new commercial contact on every page, the home
  and `/resultados/` included, which D29/D31/D33/D34 had kept without one;
  those decisions still govern each page's own content (the detail page's
  one «Conversar con Amud», none in the home or `/resultados/` body). A
  «Compañía» column, shown only when there is something to list, holds
  the live CMS pages flagged «mostrar en el footer» *and* «columna», in
  footer order. A page with neither flag is not in the footer at all. «Recursos» has one link,
  «Artículos», to the articles section (`/guias/`), shown only while the
  articles are enabled; individual articles are never listed. The section
  is called «Artículos» site-wide (was «Aprenda»): it will hold news and
  notes as well as guides; the URL stays `/guias/`. The bottom bar: the © and the independence
  line on the left; on the right, apart from them, every live CMS
  page flagged «mostrar en el footer» but not «columna», in footer order — nothing in the template names a page, so a page only appears
  once it exists and is published. Also removed: the `ServiceRequest`
  model and table (the pre-D29 request form's leftovers, admin-only).
- **D37.** (2026-11-30) *(Superseded by D42: no CMS pages; «Compañía» lists
  «Nosotros» only, D41.)* CMS pages can go in the top nav. A page gets
  «mostrar en el menú» and «orden en el menú» (admin, «Menú» section,
  publish permission), independent of its footer placement: every live
  page so flagged is listed, in menu order, in a «Compañía» dropdown
  after «Soluciones» (same panel as Soluciones; on phones, a group in the
  drawer); the trigger is a button that only opens the panel (no page of its
  own) and is marked active on any of their URLs. Reopens D35's footer-only «Nosotros», as a per-page
  choice: with no published page flagged, the menu has no «Compañía».
  After «Compañía», «Recursos»: a plain link, no dropdown, to the
  articles (`/guias/`). Then «Contacto», a link down to the footer's
  «Contacto» column (`#contacto`), shown only when that column is. Shown only while the
  articles are enabled. Menu order: Soluciones, Compañía, Recursos,
  Contacto, as in the footer.
- **D38.** (2026-12-12) Terms and conditions and the personal-data policy are
  no longer CMS pages: they are `home.LegalDocument` rows (admin, «Home», next
  to the company profile), one per kind, at the same URLs they had
  (`/terminos-y-condiciones/`, `/politica-de-tratamiento-de-datos/`, now
  reserved CMS slugs). A document is public — page, footer bottom bar (ahead of
  the CMS pages placed there), sitemap — only once its body has text; there is
  no draft status. Migration `home.0008` moved the published pages and deleted
  them from the CMS.
- **D39.** (2026-12-12) Per-client limit on document-number searches
  (`home/ratelimit.py`), against bulk harvesting. `/resultados/` and every
  radar's per-query page share one budget: 15 distinct numbers in any 60 s
  and 50 in any 24 h (sliding windows, env-configurable). A number already
  searched in the last 24 h is free (reloads, history tabs, results →
  detail), so normal use is not throttled. Over the limit: 429 with a
  friendly page, no figures. Client = the entry before the trusted proxies
  in `X-Forwarded-For` (ALB + nginx on Elastic Beanstalk), IPv6 per /64; a
  private address there means a misconfigured count and the request is not
  limited rather than putting every visitor in one bucket. Counts are rows
  of `home.SearchRateEntry` holding only HMACs of the client and the
  number, deleted after a day (Law 1581: no IP or ID in clear). Fail open
  on database errors. Not done yet: AWS WAF, Cloudflare Turnstile.
  Also on every search (same date): two required checkboxes accepting the
  terms and the data policy (`home/_search_consent.html`); the acceptance
  is not sent or stored.
- **D40.** (2026-12-12) Masking reaches unclassified numbers: a party's
  page (detail, `/resultados/`) is masked like a natural person's unless
  RUES says legal entity, or the number is unclassified and has a company
  NIT's shape — nine digits starting with 8 or 9, with or without the
  check digit (`home_extras.masks_party`). Why: RUES only knows natural
  persons registered as traders, so ~1,18 million cédula-shaped numbers
  stayed unclassified forever and showed exact amounts, courts and cities
  to whoever typed them. Measured on the RUES-classified parties, the shape
  agrees with RUES 99 % of the time (2.715 of 2.724 legal entities have
  it; 13.707 of 13.854 natural persons don't); ~70.800 unclassified
  numbers have it and stay unmasked. Not a classification and not a
  return of the check-digit rule D26 retired: nothing is written to
  `party.document_type`, the label stays «Identificación», and RUES's
  answer always wins over the shape. The error it accepts is the safe one:
  a company with an unusual number gets masked.

- **D41.** (2026-12-13) «Nosotros» moves out of the CMS into `home`, like
  the legal texts (D38): `/nosotros/` is `home/about.html` (styles in
  `css/about.css`), its copy in the template like the home's, not an
  admin-editable body — the page's design needs classes the CMS sanitizer
  strips, so as a CMS page it rendered unstyled. The CMS page's sections,
  its copy rewritten in the site's formal register (no slogans or
  automation claims): what Amud is and is not, the problem, method,
  capabilities, technology and specialised knowledge, principles, and
  «Conocer nuestras soluciones» to the home's radars; no contact of its own
  (the footer's, D36). «Nosotros» is always the first entry of the nav's
  «Compañía» dropdown and the footer's «Compañía» column, ahead of the CMS
  pages flagged for them, so both now always show. Migration `home.0010`
  deleted the CMS page; `nosotros` is a reserved CMS slug.

- **D42.** (2026-12-13) The CMS no longer has pages: `cms.Page`, its admin,
  the catch-all `/<slug>/` route, its sitemap section and the nav/footer
  placements (D36's «columna»/bottom-bar flags, D37's «mostrar en el menú»)
  are removed. Every page it served now lives in `home` — the legal texts
  (D38) and «Nosotros» (D41) — so the editorial content is the articles
  (`/guias/`) alone. Migration `cms.0008` drops the table and the redirects
  of retired page slugs (article redirects stay). With no pages to list,
  the nav's «Compañía» holds only «Nosotros» and the footer's bottom bar
  only the legal documents. A new institutional page is now a `home`
  template, not an admin entry.

- **D43.** (2026-12-13) Home and «Nosotros» split their content instead of
  repeating it. The home keeps what a visitor needs before searching:
  solutions, the problem from the visitor's side, what Amud does (the
  service list) and the trust points that bear on a search — independence,
  Ley 1581, free. «Sobre Amud» no longer summarises the company: one line
  («quiénes somos, nuestra metodología y los principios…») and «Conocer a
  Amud →» to `/nosotros/` (D33's planned link), with «Contactar a Amud» as a
  text link beside it. «Rigor y transparencia» left the trust section: it is
  «Nosotros»'s principles. «Nosotros» keeps who Amud is and is not, the
  problem from the information's side, method, capabilities, approach and
  principles; nothing moved from it to the home.

- **D44.** (2026-12-13) First prospect list, at the user's request: legal
  entities likely to appear in 2027-1, from the published history (D04's
  ground truth, now used to pick whom to approach). Scope: legal entities
  only — RUES `legal_entity`, or unclassified with a company NIT's shape
  (D40's rule) — never natural persons (D24 stands). Criterion: 4 or 5 of
  the last 5 publications, or 100+ deposits in them; ranked by expected
  value (backtested reappearance rate × average value per appearance). An
  internal analysis file (`web/var/`, not versioned, not served), not a
  `marts` table or a web feature. How and whether these companies are
  approached is a separate decision (outreach is still out of scope).

- **D45.** (2026-12-20) Site redesign, iterated on a design canvas («con
  color» variant) and implemented at the user's request. Supersedes D33's
  home structure and D43's home/«Nosotros» split, and D35/D37's nav. What
  changed:
  - **Light theme.** The navy bands (home hero, landing hero, results
    header, footer) are gone: the site sits on #F7F8FA with an ambient
    white / pale blue / mint gradient; navy #172B42, teal #29AE9D (text
    #1A7D70), mint #E4F4F0 and pale blue #E8F1F8 surfaces. Eyebrows are
    sentence-case mint pills; headings never end in a period.
  - **Home = the search, nothing else.** «Identifique recursos que podrían
    pertenecerle» / «Explore las posibilidades de recuperarlos.», the
    search to `/resultados/`, its hint pills and consent, and «Conozca
    Amud →» to `/nosotros/`. No solutions, problems, about or trust
    sections; no contact in the body.
  - **«Nosotros» carries the company:** «Quiénes somos» («Inteligencia sobre
    derechos económicos» — since 2026-12-23; was «Monitoreamos, identificamos,
    analizamos y gestionamos derechos económicos» —, paragraph,
    the independence notice), «Nuestras soluciones» (`#soluciones`, the
    radar cards — `/radares/` now redirects here), «Problemas que
    resolvemos» (four), «Cuatro capas de una misma operación» (Monitoreo,
    Identificación, Análisis, Gestión) and the search. The old method,
    capabilities, approach and principles sections are gone.
  - **Nav:** Consultar · Nosotros · Soluciones (the radars dropdown). No
    «Compañía», «Recursos», «Contacto» or «Consultar gratis» button.
  - **Footer:** «No deje que sus derechos económicos queden sin reclamar»
    with «Conversar con Amud» (D36's WhatsApp, only when the profile has a
    phone) — left out on the home, `/resultados/` and the detail page —, then © with the one independence text used
    everywhere («Empresa privada e independiente. No pertenece al Estado ni
    está vinculada a ninguna entidad gubernamental.») and the links
    (Consultar, legal documents, Artículos, email).
  - **Landing:** «Lo que muestra la consulta» removed; D32's «Por su cuenta /
    Con Amud» comparison replaced by «Puede reclamar sus derechos
    directamente y sin costo» (no need for Amud or any intermediary) and a
    mint «¿Qué aporta Amud?» box with the landing's one «Conversar con
    Amud», then the independence line. Its search button reads «Consultar».
  - **Copy:** «despacho», never «juzgado», outside a court's own name,
    across the landing, detail page, services and radar card.
  - **Detail page:** the services list after the results (D31) is replaced
    by the four layers (`home/_layers.html`, shared with «Nosotros»), with
    its one «Conversar con Amud» and «Conozca Amud →»; `home/services.py`
    is gone. «Verificar estos depósitos ↓» still scrolls there.
  - **`/resultados/` with no match** gets one contact (amends D34, which
    had none): under the «no descarta» note, «Si cree que tiene recursos a
    su favor o quiere investigarlo más a fondo, escríbanos y lo revisamos
    con usted.» and «Conversar con Amud» to WhatsApp, message naming the
    number and that nothing was found — like the detail page's no-match
    (D32), never a promise of a finding. With a match, still none.
  *(Amended 2026-12-23, SEO review, `docs/seo-strategy.md`:* the
  «Monitoreo» layer ends with «y seguimiento de procesos judiciales y de
  sus actuaciones» — the follow-up service named where it already lives,
  no page of its own; «Análisis» reads «sobre la información judicial y
  económica»; the landing's lede adds «también llamadas títulos
  judiciales» and «Conozca Amud →» sits beside its «Conversar con Amud».
  «Inteligencia patrimonial» is retired from titles, descriptions and
  schema; the company's term is «derechos económicos».)*
  Not changed: `/resultados/` and the detail page's structure, masking,
  rate limit, consent, nothing stored. Open: the layers promise analysis
  (metrics, portfolio view) and monitoring «anticipada» — never automatic
  or with alerts (D30/D31); «sin costo» means no fee for claiming directly,
  not that the procedure has no expenses.

- **D46.** (2026-12-25) Contact page and a site-wide visual language,
  iterated on design canvases and approved by the user before any code.
  Supersedes D45's light theme (its structure and copy stand). What changed:
  - **`/contacto/`** (`home/contact.html`): «Cuéntenos su caso y lo revisamos
    con usted», four subjects (result of a consultation, verification and
    recovery, monitoring of judicial processes, other) and a panel with two
    buttons, email first and WhatsApp second, that open the visitor's own
    app. The address and the number are not shown in the page's body (the
    user removed them): the button is the action. Both come from
    CompanyProfile, each shown only when filled; WhatsApp opens with no
    message written. No form, nothing stored, no footer closing statement.
    «Contacto» is the last entry of the nav and is in the footer links.
  - **The cover.** Every page opens on navy with one drawing of lines and
    points (`static/img/cover-lines.svg`), faded behind the text: tall on the
    home, medium on «Nosotros», contact and the landing, low on results,
    detail, articles, legal texts, 404 and the search limit. On phones the
    lines are fainter and the points out of view. Below it, pale blue and
    white bands alternate; a section's action sits in a deeper blue panel
    beside its text; cards are white without borders; eyebrows are plain teal
    text, not pills; WhatsApp contacts are filled teal buttons.
  - `/resultados/` no longer repeats the search in its header: «Volver al
    inicio» there and the closing «Consultar otro número», now also shown
    when the number looks invalid.
  Not changed: page structure and copy otherwise, masking, rate limit,
  consent, and how many contacts each page has.

- **D47.** (2026-12-25) Every contact leads to `/contacto/`, at the user's
  request. «Conversar con Amud» (footer statement, landing, detail page and
  both no-match pages) and the history's «Consultar el histórico» are links
  to the contact page; no page but that one opens WhatsApp or email. This
  replaces the wa.me links of D29–D46 and their messages naming the number
  consulted (restored by D48). `CONTACT_WHATSAPP_NUMBER`
  is gone — the number is CompanyProfile's alone. The footer no longer shows
  the email. Also: the home's «Conozca Amud» is an outlined button; the
  landing's claim section is a disclosure («Siempre puede reclamar
  directamente y sin costo») linking to the Rama Judicial's own deposits
  page; the cover's lines move like waves (`js/cover_waves.js`, a canvas),
  still when the visitor prefers reduced motion.

- **D48.** (2026-12-25) The messages naming the number are kept, at the
  user's request: contacts on a per-query page (results without a match, the
  detail page with or without one, «Consultar el histórico») link to
  `/contacto/?nit=…`, and the contact page opens WhatsApp and the email with
  the message written, saying so on the page. The link carries the number,
  its type and the radar, never the text (`home/contact.py`); each radar
  words its own (`RadarSpec.contact_message`). With a number the page is
  noindex and not cached. Contacts on other pages open without a message.

- **D49.** (2026-12-25) The first scope's deposit preview shows whatever the
  state of its claim window, at the user's request (D29 had it only while
  open): same three rows, same server-side masking. With the window closed
  it is tagged «Plazo vencido» and has no «Verificar estos depósitos»
  *(button superseded by D50)*.

- **D50.** (2026-12-25) The first scope reads the same with the window open or
  closed, at the user's request: its tab always goes first and opens first,
  and the preview ends in «Solicitar informe completo», to `/contacto/` with
  a message naming the number and asking for the report. It replaces
  «Verificar estos depósitos ↓» and reverses D31's rule of not offering the
  full detail; nothing is delivered on the site, no form, nothing stored. The
  history's samples are now built and masked by `preview.py` too: they showed
  in clear what the preview of the same publication hides. Open: what the
  report contains, and how the requester's identity is checked before sending
  one about a natural person (D24, Law 1581).

- **D51.** (2026-12-25) The detail page, when there is a match, also carries
  the landing's «Siempre puede reclamar directamente y sin costo» section,
  after «Cómo leer este resultado» and before the four layers, at the user's
  request: one template (`_claim_directly.html`) for both pages. There it has
  no buttons of its own; the services right below have the same two.

- **D52.** (2026-12-27) Security hardening after an internal OWASP audit, at
  the user's request. Summernote's editor and upload routes require staff
  (the package leaves them open to anyone) and jQuery is served from the
  site. Admin login: five failures from one client lock it out for an hour
  (`django-axes`), counted by client and never by username, so nobody can
  lock an editor out. Headers: Content-Security-Policy (the admin has its own,
  looser one), Permissions-Policy, HSTS at 30 days, and `private, no-store` on
  the per-query pages. `DJANGO_DEBUG` is off unless set and the app refuses
  to start without its own `DJANGO_SECRET_KEY`. `/.well-known/security.txt`
  points to `/contacto/`. CI: read-only token and actions pinned by commit.
  Open: a second factor for the admin, and `sqlparse`, held back by
  dbt-core.

- **D53.** (2026-12-27) nginx's access log no longer holds the numbers people
  search: `.platform/nginx/nginx.conf` replaces Elastic Beanstalk's own (a
  copy of it, taken from the instance) and logs the path and the Referer
  without their query strings. It also hides the nginx version. nginx's error
  log still writes the whole request when one fails; its rotation is the
  platform's. After a platform update, compare the copy with the original.

- **D54.** (2026-12-27) GitHub Actions reaches AWS through OIDC, no longer
  with stored keys (amends D25): role `claims-engine-github-oidc`, only from
  this repo's `main`, reads the bucket and writes `staging/` and `core/`,
  never `raw/`. Site: WAF `amud-web` on the load balancer (IP reputation, a
  rate limit on the per-query pages and one on the admin login), in count
  mode for a week before blocking; CAA records for Amazon and GoDaddy.

- **D55.** (2026-12-27) Site redesign, iterated on a design canvas
  («Rediseño conceptual de Amud») and applied to every page at the user's
  request. Supersedes D46's visual language and D45's nav, footer and order
  of «Nosotros». What changed:
  - **Look.** White ground instead of the navy cover; the waves are drawn on
    white behind a page's opening and on navy behind its closing search, and
    keep clear of the text. Schibsted Grotesk for headings (served from the
    site), Inter for text, no eyebrows. `site.css` was rewritten, not
    layered on; icons are Lucide, inline (`{% icon %}`).
  - **Search.** One navy box everywhere (`home/_search_form.html`): number,
    button, both acceptances and, on a radar, the scope selector. What is
    missing is said inside the box. It accepts 5 to 15 digits (the canvas
    drew 6 to 10; the data has thousands of 5 and 11 digits). The number is
    grouped while typing and sent as digits only. No example number.
  - **Home.** The search, and under it «Conozca Amud» and «Conversar con
    Amud», to the contact page: the home had no contact of its own (D45).
  - **Nav:** Nosotros · Soluciones · Contacto and a «Consultar» button, to
    the page's own search or the home's. **Footer:** columns Amud, Soluciones
    and Legal, and the independence line; the closing statement «No deje que
    sus derechos económicos queden sin reclamar» is gone.
  - **«Nosotros»:** problems, the four layers, then the solutions, whose card
    no longer carries the legal terms or the corpus figures (they are on the
    landing), and the search. **Contact:** one screen.
  - **Landing, results and detail:** same content and rules in the new
    layout; the no-match pages put the contact beside the «no descarta» note.
    Kept although the canvas did not draw them: the distribution
    charts, «Ver datos», the landing's breadcrumbs and related articles.
  Not changed: masking, rate limit, what is sent or stored, that every
  contact leads to `/contacto/`.
  *(Amended 2026-12-27, at the user's request:* the whole search box shows
  without scrolling where a page opens with it, and on arriving at a closing
  search, from a 360 × 640 phone and a 650 px high laptop up. On the landing
  it comes before the latest-period card on phones, and beside it on laptops.
  The menu opens with «Inicio», and the footer's line is CompanyProfile's
  description. On phones: the lines keep clear of whole text blocks, sections
  share one 56 px space, contact's buttons come right after its title, and
  chart bars take the full width. Shorter copy on «Nosotros», the landing and
  the monitoring layer, never on the claim section, whose wording and closing
  note are the user's (modelled on DueBack's «You can always claim for free»); contact's title is «Conversemos sobre sus derechos
  económicos», which reads for companies and persons alike. On
  phones the figure on `/resultados/` shows on the first screen.)*
  *(Amended 2026-12-28, at the user's request:* in the phone menu «Soluciones»
  opens in place and shows each radar's card inside it, instead of linking to
  `/nosotros/#soluciones` with the cards loose below «Contacto».)*

- **D56.** (2026-12-28) New copy, worked on a canvas with the user, same design.
  Amud finds value that goes unnoticed: no «tecnología» or «innovación» to
  describe itself, and «derechos económicos» (D45's term) is retired. Home
  «Encontramos el valor que pasa inadvertido»; «Nosotros» «Una visión más
  completa del patrimonio», its fourth layer now «Resultado»; landing «Capital
  detenido en depósitos judiciales», with «susceptibles de prescripción» opening
  the subtitle, and the identified value as a heading, rounded down; contact
  «¿Qué necesita encontrar?». A potential resource is never called available or
  the visitor's. Unchanged: the claim section, whose wording is the user's, and
  the legal steps. The footer's line changes by migration (`home.0011`). Open:
  page titles, descriptions, schema and the articles' heading still say
  «derechos económicos».

- **D57.** (2026-12-28) A contact band on the home, right after the search, at
  the user's request (after deckard.com's opening): navy, a radar beside the
  text, «El patrimonio no siempre está a la vista» and a button to
  `/contacto/`. The radar is the user's concept, as each solution is one; a
  city, mountains and a field of records were tried and rejected. It stands
  still when the visitor prefers less motion. Amends D45's «the search, nothing
  else»; no form, nothing stored.

- **D58.** (2026-12-28) «Nuestras soluciones» on the home, after the contact
  band, at the user's request (after deckard.com's): one coloured card per
  active radar, to its landing. Only radars that exist: today's one takes the
  whole width, several share columns. «Nosotros» keeps its own section.

- **D59.** (2026-12-28) On the home, after the solutions, at the user's request (after
  deckard.com's): a drawn consultation that plays in a loop, with a pause
  button — largest deposits, then the charts, then what the data shows, all
  things the detail page has —, and the problems Amud answers: six, each backed by
  what exists today (unknown resources, scattered information, deadlines, whose
  money it is, paperwork, follow-up of processes). Its figures are invented and
  shown under «Empresa de ejemplo S.A.S.» (the caption
  «Ejemplo con datos ilustrativos» was removed at the user's request); no impact figures, as none are
  measured. D32 removed an earlier demo because it no longer matched the detail
  page: change them together.

- **D60.** (2026-12-28) The home says who Amud is, at the user's request
  (after deckard.com's): two sentences over the site's waves on navy and
  «Conozca Amud», to «Nosotros». No client counts or impact figures.

- **D61.** (2026-12-28) The home's last strip, at the user's request (after
  deckard.com's): «¿Quiere saber qué está pasando inadvertido?», with «Hacer una
  consulta» (the search) and «Solicitar una revisión» (`/contacto/`). The user
  did not want «Conversar con Amud» here. No form, nothing stored.
  Same day: the two buttons under the home's search are gone (each is further
  down), the radar band's button reads «Solicitar una revisión» too, and copy
  assumes an established company: no «este es el primero» and no «Activo» tag on
  radars.

- **D62.** (2026-12-28) The home says Amud is a technology company that works
  end to end, from identification to materialization, at the user's request:
  not a law firm, not a financial consultancy. Amends D56, which kept
  «tecnología» out: it is now said where it defines the company (solutions,
  «Nosotros»), not repeated. «Plataforma», «cruza datos» and «analiza» describe
  what exists; never AI, real-time or automatic. Four stages (Identificación,
  Análisis, Gestión, Materialización) in the home's «Nosotros».
  Same day, at the user's request: the copy never states «somos una empresa de
  tecnología»; it shows through what Amud does.

- **D63.** (2026-12-28) One graphic per idea, at the user's request: the radar is
  Amud's image, on the home once; the waves are only a ground. On the home they
  stay behind the search, still and fainter, and are gone from «Nosotros», plain
  navy with its line of stages. No points on the waves anywhere: a lit point
  means a finding. The radar's ground is the site's navy. Amends D55, D57, D60.

- **D64.** (2026-12-28) The radar moves behind the home's search, on navy, at the
  user's request: a search is a scan. The box there is the closing search's
  darker one. The contact band (D57) and the home's waves (D63) are gone; the way
  to contact is the closing invitation (D61). Other pages keep opening on white.
  Its title is now «Encontramos recursos que pasan inadvertidos» (was D56's
  «Encontramos el valor que pasa inadvertido»).

- **D65.** (2026-12-28) The home's «Nosotros» has its own drawing at the right
  (after deckard.com's): scattered points that gather into Amud's ring, with the
  found one lit, as in the logo. Still. Under 1280 px it
  rises from the bottom right corner instead, cut, beside the link. `static/img/about-mark.svg`.

- **D66.** (2026-12-28) «Nosotros» follows the home, at the user's request. It opens
  on navy with the home's ring (D65), no waves; title «De recursos dispersos a
  resultados concretos». Its four layers are now the home's four stages,
  Identificación, Análisis, Gestión, Materialización (D62), also on the detail page,
  which shares them; the periodic review and the follow-up of processes stay in
  their text. The solutions are the home's own cards (`home/_solutions.html`), so a
  radar no longer writes one for this page (`card_template` is gone). Its closing
  search asks the home's question. Page title and description without «derechos
  económicos».

- **D67.** (2026-12-28) The deposits landing follows the home, at the user's
  request: it opens on navy over the same radar (`home/_scan.html`), as each
  solution is one, turning around the latest period's card. Title «Recursos
  detenidos en depósitos judiciales» (was «Capital detenido…»); «susceptibles de
  prescripción» stays in the subtitle's first sentence. The claim section is
  untouched.

- **D68.** (2026-12-28) The waves (D46, D55) are gone from the whole site, at the
  user's request: they said nothing of Amud. Two drawings are left, each with its
  meaning: the radar, a search (home, landing), and the ring, the company
  («Nosotros», contact). Closing searches are plain navy.

- **D69.** (2026-12-28) `/resultados/` and the detail page open on navy, flat, with no
  drawing: the data leads (D31). Every «Conversar con Amud» now reads «Solicitar una
  revisión» (D61's wording), same place and same link to `/contacto/`.

- **D70.** (2026-12-28) D62's voice reaches the other pages, at the user's request:
  «La plataforma de Amud analiza millones de registros» («Nosotros»), «Analizamos
  millones de registros» (landing), one line on contact and one on `/resultados/`.
  Same limits: never «somos una empresa de tecnología», AI, real-time or automatic.

### Architecture

- **D05.** Layered architecture: per-radar adapters → shared core → serving layer.
  A radar implements only the contract; identity, inference and serving are shared.
- **D06.** The scaling axis is the **number of radars**, not data volume. At thirty
  radars this is still small data.
- **D07.** All normalization is a pure function of (raw file + code version). Fully
  reprocessable, always.
- **D08.** Deterministic IDs by hash of the natural key, never sequences.
- **D09.** No row is dropped silently. Rejects go to a table with the reason.
  Invariant: rows ok + rejected = rows read.
- **D10.** Per-source observability (freshness, volume delta, rejection rate) from the
  first radar, not when it starts hurting.

### Stack

- **D11.** Python throughout. Parquet on S3 partitioned by period; DuckDB as the
  analytical engine; **Postgres as the serving layer only**.
- **D12.** Transformations in version-controlled SQL, not dataframe chains. Python for
  what SQL does badly: reading Excel and calling APIs.
- **D13.** No orchestrator for now — but idempotent, watermarked steps from day one so
  one can be added later without a rewrite.
- **D14.** Rejected as oversized: Spark/EMR/Glue, Redshift/Snowflake, Airflow,
  streaming. Iceberg reconsidered at three or four parallel radars.
- **D15.** Versioning enabled on `raw/`, with a lifecycle rule to Glacier.
- **D16.** Libraries: `polars`+`calamine`, `duckdb`, `pandera`, `boto3`/`s3fs`,
  `httpx`+`tenacity`, `unidecode`+`rapidfuzz`, `pydantic`, `typer`, `pytest`, `uv`,
  `ruff`, `dbt-duckdb`.

### Data model

- **D17.** Facts and inferences live in separate tables, always.
- **D18.** Canonical fields as columns; radar-specific fields in `attributes` (JSONB).
  Operating rule: before adding a column to `core`, ask whether it would make sense
  for the insolvency radar.
- **D19.** Court office key = `cuenta judicial`, not the name. The name is an attribute
  with validity ranges.
- **D20.** Enrichment is append-only and dated. A prior lookup is never overwritten.
- **D21.** A party with no enrichment is a valid, permanent state — not a pending item.
- **D22.** Economic role stored as an inference with probability and `rule_id`, so the
  criterion can change and be recomputed without touching facts.

### Privacy

- **D23.** *(Amended by D26, 2026-08-17 — see below.)* Records keyed by cédula are
  enriched the same as any other match, in separate storage with restricted access.
  An indexed database of national IDs with amounts, names and cities is in practice a
  wealth profile of natural persons; the source being public does not exempt it from
  Law 1581 once enriched and commercially exploited. The restricted-access storage
  requirement is the part of this decision that survives D26 unchanged — only the
  "stored unenriched" framing was wrong.
- **D24.** *(Activated by D28, 2026-08-22 — see below.)* If natural persons are
  ever served, the model is self-lookup — the person enters their own ID and
  sees only their own record — never outbound. Unaffected by D26: it governs
  the serving layer, not whether ingestion enriches.
- **D26.** (2026-08-17) The working assumption behind D23 — "only NITs appear in
  RUES, so enrichment is legal-entity-only" — is wrong. A natural person registered
  as a *comerciante* obtains a NIT derived from their cédula and has a RUES record
  like any company. Consequence: `document_type` is no longer inferred from the DIAN
  check-digit algorithm before deciding whether to query RUES (old rule 8). Every
  `document_number` is queried against RUES with no pre-filter, RUES's own
  `Categoria` field becomes the authoritative source for `document_type`, and every
  match is enriched — name, status, `attributes` — with no discrimination by
  category. This does not relax the privacy posture: D23's restricted-access storage
  requirement for cédula-keyed records still applies, now to a larger set of records
  than before (every enriched natural person, not zero of them), and D24's
  self-lookup-only serving constraint is untouched. Supersedes the "check-digit
  below 85% join rate" framing in the Phase 5 row of §7 and the `document_type`
  discussion in §6 and the Phase 3 findings in §7 — both predate this decision and
  describe the mechanism it replaces.
- **D28.** (2026-08-22) The web document-number search now serves natural
  persons as well as legal entities — activating what D24 described as a
  future possibility ("if natural persons are ever served"). Nothing changes
  underneath it: the search already had no document-type pre-filter
  (consistent with D26 — the UI never knows in advance what kind of party
  it's looking at), the interaction is still one document number in, one
  record out (D24's self-lookup pattern, unchanged), and cédula-keyed data
  still sits in the restricted-access storage tier D23 requires. What
  actually changed is web-layer copy and labeling: the search placeholder,
  hint text, and hero/landing copy now say "NIT o cédula" instead of assuming
  a company, and `/resultados/` and the radar detail page show "Cédula"
  rather than "NIT" as the field label when `party.document_type` is
  `natural_person` — falling back to "Identificación" when `document_type`
  is unclassified, since (per D26) a RUES miss is a permanent-valid unknown
  state, not evidence of either category. No pipeline, storage, or model
  change — this is a `web/`-only decision.

### Automation

- **D25.** GitHub Actions runs the pipeline commands, one workflow per phase
  (`.github/workflows/`: `profile-s3-prefix`, `normalize-s3-prefix`, `build-lineage`,
  `build-identity`, `build-lifecycle`, `enrich-parties`), triggered manually except
  `enrich-parties` (daily cron, `--limit 1000`) and `build-identity`, which chains
  via `workflow_run` right after (see D27). *(Originally also chained a second
  `check-document-types` workflow via `workflow_run` right after `enrich-parties` —
  retired by D26, folded into the single `enrich-parties` workflow.)* This is the
  "one can be added later" from D13, not a reversal of D14 — cron plus a
  `workflow_run` chain has no DAG engine, no backfill UI, and no cross-run state,
  unlike Airflow/Dagster. AWS auth is static access keys (`AWS_ACCESS_KEY_ID` /
  `AWS_SECRET_ACCESS_KEY` repo secrets) for now, not OIDC role assumption —
  acceptable to revisit once the pipeline is more than one person's tool.
- **D27.** (2026-08-17) `build-identity` now runs automatically via `workflow_run`
  right after `enrich-parties` succeeds (gated the same way the old
  `check-document-types` chain was — `github.event.workflow_run.conclusion ==
  'success'`, never chaining onto a failed run). Since D26, `document_type` on
  `core/party` only ever gets updated by re-running `build-identity` after
  enrichment makes progress (`identity.apply_rues_classification`) — without this
  chain, newly-learned classifications would sit in `core/enrichment/` doing
  nothing until someone remembered to trigger `build-identity` by hand.
  `build-identity` is a full rebuild from staging + accumulated enrichment history,
  not a live RUES call, so chaining it daily costs no rate-limit budget, unlike
  chaining another RUES-calling workflow would.

---

## 6. Data model

Revised for Phase 1 against the real Phase 0 findings (§3) — the first draft of this
model was written before any real file had been examined and got the grain wrong.

**What Phase 0 forced to change, and why:**

- **`(period, deposit_no)` is not a reliable unique key.** Verified empirically: in
  2026-1 and 2022-2 the deposit-number column ties 1:1 with rows (distinct count ==
  row count). But 2017-1 repeats deposit numbers heavily — 117,690 rows / 102,929
  distinct in one sheet, 115,246 / 101,394 in the other. That file carries a
  `FECHA DE LA ACTUACIÓN QUE DIO FIN AL PROCESO` column no later file has: it's
  tracking one row per **case action**, not one row per deposit. The staging grain
  has to anchor on the physical row, which is always unique — not on a business key
  that only holds from 2018 onward.
- **`sheet` is not a property of `file`.** A single file can hold two meaningful
  sheets — 2017-1's two classification sheets, 2018-2's summary + detail sheets —
  reading only "the first sheet" silently returns the wrong data (see §3). `sheet`
  belongs on the row's identity, not the file's.
- **Column position isn't stable either** (`No. Depósito` is column 0 in 2026-1 but
  `Clasificación` is column 0 in 2022-2) — column-mapping in `normalize()` must be
  name- and `schema_version`-driven, never positional.

### Staging — one table per radar

`stg_jd_published_deposit` — grain: **`(capture_id, sheet, source_row)`**, the
physical row as published. Fields as received, with normalized versions alongside
(`plaintiff_id_raw` next to `plaintiff_id`), plus `deposit_no_raw` / `deposit_no` as
a *business-key candidate* — usable for identity/dedup from 2018 onward, but not a
hard uniqueness guarantee (2017-1 violates it). Also `sheet`, `capture_id`, and
`schema_version`.

`stg_jd_reject` — raw row plus reason. Also covers a whole-sheet failure (mirrors the
profiler's `<READ_ERROR>` pattern in `profiling.py`), so one unreadable sheet doesn't
silently drop everything in it.

### Core — shared canonical model

| Table | Grain and contents |
|---|---|
| `source` | Radar registry: name, cadence, contract |
| `file` | The published object: `source_id`, `period`, `uri`, `content_hash`, `detected_at`. No `sheet` — see above |
| `capture` | A run over a file: `code_version`, `schema_version`, `executed_at`, `rows_read`, `rows_ok`, `rows_rejected`, `status`. Counts summed across every sheet in the file |
| `claim` | A claim with stable identity: `type`, `amount_cop`, `origin_date`, `legal_basis`, `claim_route`, `court_id`, `case_number` (nullable — see below), `attributes` (JSONB) |
| `observation` | A claim in a capture. Append-only. Grain `(capture_id, sheet, source_row)` |
| `claim_party` | N:M bridge with `procedural_role` (fact as declared by the source). `attributes` (JSONB) can carry a source-declared party name when the source gives one (2017-1 only — see below) |
| `party` | `document_type` (binary: `legal_entity` \| `natural_person`), `document_number`, `document_type_confidence`, `document_type_rule_id`. Sourced from RUES's `Categoria` field (D26), not inferred — see below. The system's core asset |
| `enrichment` | `party_id`, `source`, `queried_at`, `result`, `name`, `active`, `attributes` (JSONB), `categoria`. Written for every RUES match, any `document_type` (D26) |
| `court` | Key derived from `cuenta_judicial`; specialty, city, judicial district |
| `court_name` | Name history with validity ranges |

**`claim.case_number`:** promoted to a real column rather than `attributes`. Only
2017-1 has it today (1 of 17 files), but it passes the project's own test for a core
column (D18: "would the insolvency radar want this?" — yes, every legal claim has a
case number).

**Source-declared party names go in `claim_party.attributes`, never through
`enrichment`.** The distinction is no longer about *who* the party is (rule 8 pre-D26
protected natural persons specifically); it's about provenance. `claim_party.attributes`
holds a name the public file already states — recording it isn't a lookup. `enrichment`
holds the result of an active RUES query, now taken for every party regardless of
`document_type` (D26). Cédula-keyed records in either table still sit in the
restricted-access storage tier D23 requires.

**Full lineage chain:** `observation → capture → file` yields the period, URI, sheet
and exact source row behind any value in the model.

**`party.document_type_confidence` + `document_type_rule_id` living directly on
`party`, not a separate marts inference table:** matching a raw ID to a document type
is identity resolution, which the layer table explicitly permits `core` to do (unlike
economic role or deadline, which are business conclusions rule 5/6 reserve for
marts). The `rule_id` column keeps rule 5's "inferences stored with a probability and
a rule_id" intact even though the table itself stays in `core`. As of D26, the values
populating these columns come from RUES's `Categoria` field on a match
(`rule_id = rues_categoria`, `confidence = 1.0`) — never from the DIAN check-digit
algorithm described in the Phase 3 findings (§7), which this decision retires as the
classification mechanism. A clean RUES miss (`rule_id = rues_not_found`) is
deliberately *not* treated as evidence of `natural_person`: only two candidate
numbers are ever tried per party (the stored form and, for NIT-candidate lengths, the
check-digit-stripped base — see `enrichment._candidate_document_numbers`), so a real
legal entity can miss for reasons unrelated to what it actually is, and there's no
measured error rate to calibrate a confident guess either way — the same
unfalsifiable-confidence problem D26 retired the check-digit heuristic for in the
first place. `document_type`/`confidence` stay null on a miss; the party remains
unclassified, the same permanent-valid-state D21 already gives a party with no
enrichment at all.

**`enrichment.categoria` stores whatever RUES's `Categoria` field actually says,
verbatim, on every match** — not filtered through the `document_type` mapping.
Classification is a substring match on the normalized value (`JURIDICA` /
`NATURAL`), not a closed whitelist of two exact strings, so real variants
("PERSONA JURIDICA EXTRANJERA", "PERSONA NATURAL COMERCIANTE", ...) still resolve
correctly without needing to be enumerated in advance. A `categoria` this doesn't
recognize as either shape (e.g. a RUES record that isn't a persona classification
at all) still gets fully enriched — `name`/`active`/`attributes` never depend on
whether `document_type` could be derived — and the raw value is never dropped,
only the derived binary classification stays honestly null
(`rule_id = rues_categoria_unrecognized`). Same principle for the company-detail
call: `attributes.detail` holds the entire detail response RUES returns, not a
cherry-picked sub-key — an earlier version of this code kept only `detail`'s
`registros` key and silently dropped the rest.

Note on `enrichment`: fields like registration status are RUES-specific and live in
`attributes`, not as columns. Only `name` and `active` are cross-source. Per D26,
`enrichment` rows are written for every RUES match — `document_type` no longer gates
which parties get queried or enriched.

### Marts — inferences and serving

| Table | Contents |
|---|---|
| `inferred_role` | Procedural role → economic role, with probability and `rule_id` |
| `deadline` | Per-claim deadline by type and legal basis, with confidence |
| `party_summary` | Per party: claim count, aggregate amount, court offices, radars where it appears |
| `prioritized_claim` | Serving view: fact + enrichment + role + deadline + score. The only thing materialized into Postgres |

**`deadline` and the unclaimed/special-condition classification:** this is never a
fact column, even though 2017-1's sheet split makes it look like one there. Where the
source states it explicitly (2017-1), that becomes a strong input feature to the
`rule_id`/confidence computation; every other period infers it purely from
`Fecha Constitución` (the 10-year special-condition threshold, per §2). The
classification itself always lives in the inference layer — never a fact column,
regardless of how strong the source signal is for a given period. Keeps rule 5/6
(facts and inferences never share a table) intact despite the input's provenance
differing by period.

### Model validity test

Mentally model radar 2 (Supersociedades insolvency creditor claims). If `claim`,
`party`, `claim_party` and `observation` absorb it with only a new `type`, a new
`source_id` and different `attributes` content, the model holds. If it needs new
columns on the canonical table or an `insolvency_claim` table, the model is still
judicial deposits wearing a generic name.

Holds for this revision: `case_number` generalizes (insolvency claims have case
numbers too), the `(capture_id, sheet, source_row)` grain is source-shape-agnostic,
and `sheet` sits at the row level so a single-sheet insolvency file costs nothing —
`sheet` is just always the same value for every row in that source.

---

## 7. Phase plan

| Phase | Objective | Exit criterion |
|---|---|---|
| **0. Profiling** | Discover schema drift 2017–2026 before designing the normalizer | Column × file matrix and list of unstable columns |
| **1. Canonical model** | Fix grain, keys, dimensions, layers, partitioning, lineage | One-page data dictionary |
| **2. Ingestion** | 20 heterogeneous spreadsheets → one table | Reconciliation: ok + rejected = read, on every file |
| **3. Identity** | Canonical court offices and parties | Done: 4,574 canonical courts, 1,249,652 canonical parties (82,472 legal-entity, 6.6% of parties but ~34% of plaintiff-side deposit value) |
| **4. Lifecycle** | From semiannual snapshots to a time series | Done: cross-period persistence is near zero (0.0–1.5% per half-year step, measured across all 15 consecutive period pairs) — the expected answer, not a bug (see findings below). 2,818,890 claims, 2,878,335 observations (1.02/claim), 4,471,404 claim_party links |
| **5. Enrichment** | `document_number` → RUES record with name, status, contact, for any `Categoria` (D26) | Measured join rate across all parties, not just NIT-shaped numbers |

Phases 0–4 depend only on data already in hand: they are the critical path.

**Phase 6 (Role and filter) removed from the active plan, 2026-08-07.** Was: decide
who owns the money (`inferred_role`, `deadline` marts), exit criterion precision
against 30 hand-labeled cases. Building the inference logic itself doesn't need
anything beyond `core` (Phases 3–4). What blocks the exit criterion is that
*validating* it has no automated path today: there's no radar for the case-lookup
portal (§3's "path 1", never built — only path 2, the semiannual file, exists), and
most of the history has no `radicado` to find a case by (open risk #2, itself
unmeasured — "measure on 5 real cases before committing to margins" hasn't
happened). So precision-checking 30 cases means 30 manual portal lookups, each
preceded by reconstructing which case a deposit even belongs to. Deferred rather
than built partially against an unmeasured validation cost — matches the project's
own stated preference: "0–4 done well beats 0–6 done partially." Revisit once
either the case-lookup-portal radar exists or the per-case reconstruction cost
(open risk #2) has actually been measured.

Phase 0 tooling: `claims-engine profile-s3-prefix` (`src/claims_engine/profiling.py`).
Detects the header row per sheet (never assumed), profiles every sheet in every file
(not just the first), and degrades a single unreadable sheet or file to a `<READ_ERROR>`
row instead of aborting the run. Output: `docs/phase0_schema_matrix.csv`, covering all
17 real publications (2017-1..2026-1). Reusable as-is for profiling future radars.

**Phase 3 findings.** The draft exit criterion ("court count in the hundreds, not
thousands") was a pre-data guess, not a real target — Colombia genuinely has
thousands of individual court offices (juzgados), so 4,574 is a plausible true count,
not a bug. `court_account` needed left-padding to 12 digits (11 vs 12-digit variants
of the same real account) and outright exclusion for 2020-1's corrupted values
(anomalous lengths from 1 to 15 digits, unique to that one file) — rows that fail this
end up with `court_id = NULL` rather than a bogus court, same as the 2017-1/2018-1/
2018-2 rows that never had a `court_account` column at all. `document_type`
(legal-entity vs natural-person) is source-declared in exactly 1 of 17 periods
(2023-2), and even there is inconsistent (9 raw label variants). At the time of this
finding, every other period was classified via Colombia's public DIAN mod-11 NIT
check-digit algorithm — a plain length cutoff wasn't viable, since real NIT and
cédula lengths overlap heavily (10 digits is the single largest length bucket in the
whole dataset, for both). **Superseded by D26 (2026-08-17):** the check-digit
heuristic assumed only legal entities hold NITs, which is false for comerciante
natural persons; `document_type` is now sourced from RUES's own `Categoria` field
in Phase 5 rather than guessed in Phase 3, per §6. Tooling: `claims-engine
build-identity` (`src/claims_engine/identity.py`), writing
`core/{party,court,court_name}/current.parquet` — a full rebuilt-in-place snapshot,
not period-partitioned like staging.

**Phase 4 findings.** The draft exit criterion ("what % of deposits published in
2019 still appeared in 2021") assumed a rich, growing time series. The measured
answer is that cross-period persistence is small — 0.0–1.5% of a period's distinct
claims reappear in the next period, checked with two independent keys
(`court_account`+`deposit_no`, and separately `court_account`+`amount_cop`+
`origin_date`) to rule out a key artifact. This matches §2's own framing: the
semiannual file is "the eviction notice — the last 20 business days of the asset's
life," not a persistent watchlist, so a deposit is expected to appear once and then
resolve (claimed or swept), not recur. The low number is the correct finding, not a
sign the model is wrong. Within-period duplicate `(court_account, deposit_no)` rows
(heaviest in 2019-1: 147,464 rows, 134,788 distinct keys) were checked directly and
are literal re-publication of the same deposit (identical amount/date/parties), not
different deposits colliding on a number — they collapse into multiple
`observation`s of one `claim`. A much smaller residual of *genuine* key collisions
(same key, actually different content) exists — mostly single digits per period, but
3,235 in 2024-1 — resolved by taking the most recent observation's values, not by
reconciliation. `court_account` is missing entirely in 2017-1/2018-1/2018-2;
2018-1/2018-2 fall back to `deposit_no` alone (verified reliable there), but 2017-1 is
excluded from claim identity altogether — its rows are case actions, not deposits
(established in Phase 1), so no reliable claim key exists for it at all. Tooling:
`claims-engine build-lifecycle` (`src/claims_engine/lifecycle.py`), writing
`core/{claim,observation,claim_party}/current.parquet`.

---

## 8. Open risks and unresolved questions

1. **Precision of the "plaintiff = creditor" filter.** The court office gives specialty
   and hierarchy, not case type. A civil municipal court hears both enforcement and
   declaratory cases. The rule does not reach the assumed certainty and cannot be
   measured from the file alone.
   *Proposed mitigation:* behavioral signal — an ID appearing as plaintiff thousands of
   times is by construction a mass enforcement creditor — plus manual validation of 30
   cases against the case-lookup portal.
2. **Real per-case cost.** Reconstructing the case file without a `radicado`. Measure
   on 5 real cases before committing to margins.
3. **`Valor` parsing.** The most expensive bug in this domain. Handled by counting
   digits after the last separator.
4. **Unclaimed vs special-condition classification.** Resolved for 2017-1: it's not a
   hidden column, it's two separate sheets (`D J EN CONDICION ESPECIAL` vs
   `D J NO RECLAMADOS`). Every file from 2018 onward has only one sheet and no column
   carries the distinction either — for those periods the classification is genuinely
   not present in the source, not just hidden. **Closed for the data ingested so
   far (2026-08-20):** every period captured by this radar to date is unclaimed-type
   only — special-condition deposits aren't part of the current dataset. This is what
   makes a uniform per-period 20-business-day claim window (`ClaimWindow` model,
   `web/judicial_deposits/models.py`) legally sound to apply corpus-wide without
   per-row classification. Revisit if a future capture ever ingests a special-condition
   sheet (as 2017-1 had) — the window logic would need to exclude those rows or gain a
   second, constitution-date-based rule.
5. **Currency of the 2026-1 publication.** If live, a 20-business-day clock is running.
   Determines whether the history is a museum or includes still-claimable money.
6. **Maintenance as the real scaling limit.** Each radar is a permanent liability:
   sources that change format without notice, portals that go down. At twenty radars
   something will almost always be broken. Hence D10 and isolation between radars.
