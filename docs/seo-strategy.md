# Estrategia SEO — Amud Technologies

Diagnóstico, palabras clave, arquitectura, optimización por página, plan
editorial, política de indexación, medición y hoja de ruta del sitio público
(`web/`, https://www.amudtech.com). Versión 2, 2026-12-10; sustituye a la del
2026-11-07, cuyos pendientes vigentes se recogen aquí.

**Principio rector.** Amud es una empresa de inteligencia patrimonial que hoy
tiene un radar, el de depósitos judiciales. La home posiciona la empresa y la
categoría; cada radar posiciona su producto; los artículos captan la intención
informativa y la llevan al radar que corresponde. Ninguna página compite con
otra por la misma intención.

**Límites de este documento.** Sin acceso a Google Search Console, GA4,
Keyword Planner ni herramientas de volumen (Semrush, Ahrefs), **no contiene
cifras de volumen, tráfico ni posiciones**. La investigación de palabras clave
se hizo observando resultados de búsqueda (qué tipo de página posiciona y
quién la publica), con un buscador cuyo índice no es el de Google Colombia: la
competencia indicada es cualitativa y hay que validarla con Search Console (§9).

---

## 1. Diagnóstico (estado medido en producción el 2026-12-10)

### 1.1 Lo que está bien

- HTTPS, apex → www con 301, `/radares/` → `/#radares` con 301, URL sin barra
  final → con barra (301).
- HTML renderizado en servidor; el JavaScript solo convierte paneles en
  pestañas y muestra el progreso de la búsqueda: el contenido es rastreable.
- HTML comprimido (gzip); CSS y fuentes con nombre versionado y caché de un
  año (`immutable`); sin frameworks de JavaScript. Home ≈ 20 KB de HTML,
  landing ≈ 51 KB.
- Canonical autorreferencial en las páginas públicas; los parámetros
  ajenos (`?utm_source=…`) no generan duplicados porque el canonical apunta a
  la URL limpia.
- Sitemap generado que solo incluye contenido publicado: home, landing del
  radar y páginas del CMS. `/guias/` entra solo cuando hay artículos.
- Páginas por consulta con la política correcta (§8).
- Datos estructurados válidos y fieles al contenido: `Organization` (con
  `@id`) en todo el sitio, `WebSite` en la home, `Service` y `BreadcrumbList`
  en la landing, `Article` y `BreadcrumbList` en artículos y páginas.
- Un H1 por página, jerarquía H2/H3 ordenada, imágenes con `alt`.

### 1.2 Problemas encontrados

| # | Problema | Prioridad | Estado |
|---|---|---|---|
| P1 | **Política de tratamiento de datos y Términos publicados con marcadores sin completar** (`[RAZÓN SOCIAL]`, `[NIT]`, `[DOMICILIO]`), visibles también en sus meta descriptions. Para un sitio que cruza números de identificación con dinero es la señal de confianza más dañina del sitio, y un riesgo frente a la Ley 1581 de 2012 | **Crítica** | Pendiente: contenido del CMS (§6.2) |
| P2 | **El centro de recursos está vacío**: ningún artículo publicado; `/guias/` se sirve `noindex` y no está en el sitemap (correcto mientras esté vacía). Toda la intención informativa de depósitos («qué es», «cómo reclamar», «cuándo prescribe») queda sin página que la capte | **Alta** | Plan editorial (§5) |
| P3 | H1 de la landing leído como «Depósitos judiciales**S**usceptibles de prescripción» (el subtítulo es un `<span>` de bloque sin espacio delante); igual en el H3 de la tarjeta del radar en la home y en `/resultados/` | Alta | **Corregido** |
| P4 | Title de la landing de 80 caracteres: Google lo corta hacia los 60 | Alta | **Corregido** (60) |
| P5 | `Service` de la landing describía el dinero («Dinero constituido en procesos judiciales…»), no el servicio | Media | **Corregido** |
| P6 | Meta description de respaldo de las páginas del CMS tomada de la tabla de identificación («Dato Información Razón social…») | Media | **Corregido** (se omiten las tablas) |
| P7 | `/guias/` con H1 «Aprenda…» aunque la sección se llama «Artículos» desde D36; title de 86 caracteres | Media | **Corregido** |
| P8 | `/nosotros/`: H1 genérico «Nosotros», title de marca sin contenido («Nosotros — Amud Technologies»), meta description automática y cortada que empieza por «Convertimos información dispersa…» (expresión que las reglas de copy del sitio excluyen) | Alta | Pendiente: CMS (§4.3) |
| P9 | `http://www.amudtech.com/` redirige a `https://www.amudtech.com:443/` (puerto explícito en el destino) | Media | Pendiente: regla del listener HTTP del balanceador (AWS), fuera del repositorio |
| P10 | Sin cabecera HSTS | Media | Pendiente: activar con `SECURE_HSTS_SECONDS` empezando bajo (difícil de revertir) |
| P11 | Imagen Open Graph = icono de 180 px con `twitter:card=summary`: al compartir en WhatsApp o LinkedIn se ve un icono pequeño | Media | Pendiente: diseñar una imagen 1200×630 |
| P12 | Sin Search Console ni analítica: no hay línea base de impresiones, clics ni consultas | **Crítica** para medir | Pendiente (§9) |
| P13 | Los encabezados del footer («Soluciones», «Compañía», «Recursos», «Contacto») son H2 y aparecen en el esquema de cada página | Baja | Sin cambio (requiere ajustar estilos) |

No se verificaron Core Web Vitals de campo: requieren Search Console o
PageSpeed Insights con datos CrUX, que un sitio nuevo con poco tráfico puede
no tener todavía. Por construcción (HTML ligero, sin JavaScript de render,
fuentes autoalojadas con `font-display: swap`) no se espera un problema de LCP
ni de CLS; confirmarlo en PageSpeed Insights (móvil) tras configurar Search
Console.

### 1.3 Arquitectura y canibalización

- **Home ↔ landing: sin canibalización.** La home habla de inteligencia
  patrimonial (dinero, activos y derechos económicos); los términos de
  producto («depósitos judiciales», «consulta por NIT o cédula») solo los
  lleva la landing. La home menciona depósitos únicamente en la tarjeta del
  radar (D33). Mantenerlo así.
- **`/resultados/` ↔ `/depositos-judiciales/resultado/`**: no compiten porque
  ninguna se indexa (§8).
- **Debilidad principal**: la autoridad interna se concentra en la home y la
  landing, porque no hay contenido que la reciba ni la reparta. Las rutas de
  enlace ya existen en el código (artículo → radar por categoría con el slug
  del radar; landing → artículos relacionados; footer → radares y artículos):
  solo falta el contenido.

---

## 2. Investigación de palabras clave

### 2.1 Lo que muestran los resultados

1. **Depósitos judiciales: la oportunidad más clara.** Las búsquedas
   («consulta depósitos judiciales por cédula», «cómo reclamar un depósito
   judicial», «títulos judiciales Banco Agrario por NIT», «depósitos
   judiciales prescripción») devuelven casi solo PDF de la Rama Judicial
   (autos de juzgados, circulares, manuales del portal) y el portal del Banco
   Agrario. No aparece ningún contenido editorial claro ni ningún servicio
   privado. La competencia por la intención informativa es débil en calidad,
   aunque los dominios oficiales tienen mucha autoridad.
2. **«Títulos judiciales» es el término de uso común** en juzgados y en el
   Banco Agrario; «depósitos judiciales» es el término de la ley. Hay que
   cubrir los dos.
3. **La consulta oficial tiene fricción**: según documentos de juzgados, el
   portal del Banco Agrario exige registrarse, y al menos un aviso judicial
   menciona una tarifa por consulta (dato no verificado; confirmarlo en
   bancoagrario.gov.co antes de citarlo). La consulta de Amud es gratuita y
   sin registro: es una diferencia real que el contenido puede explicar.
4. **Novedad jurisprudencial aprovechable**: la sentencia STC15773-2026 de la
   Sala de Casación Civil, Agraria y Rural de la Corte Suprema (comunicado
   del 4 de septiembre de 2026) sostiene que la prescripción de los depósitos
   judiciales **no es automática**: exige el vencimiento del término (2 años,
   3 en laborales), la publicación del inventario y que el beneficiario no
   reclame en los 20 días hábiles siguientes. Es el tipo de contenido
   reciente y citable que posiciona y que citan los motores de IA. Leer el
   texto íntegro con un abogado antes de publicar.
5. **«Inteligencia patrimonial» no tiene un uso establecido en Colombia**: los
   resultados la asocian a gestión patrimonial familiar (bancos, consultoras)
   e inteligencia estatal. Sirve como **término de marca y de categoría**
   (home, Nosotros, schema, menciones externas) para que buscadores y motores
   de IA lo asocien a Amud, pero no hay que esperar tráfico de esa búsqueda.
6. **«Investigación de bienes», «rastreo patrimonial», «identificación de
   activos»** responden a una intención distinta: averiguar los bienes de
   *otra* persona para embargar o cobrar (firmas jurídicas y de rastreo
   patrimonial). Es investigación de terceros, incompatible con el modelo de
   autoconsulta (D24). **No perseguirlas.**
7. **«Dinero sin reclamar Colombia»**: los resultados son de prensa
   (Portafolio, Semana, La República) sobre cuentas de fallecidos, pensiones y
   subsidios. Amud no cubre esas fuentes: un artículo general solo es honesto
   si dice qué cubre Amud y qué no, con enlace a la entidad de cada caso.
8. **«Acreencia»** es un término jurídico y concursal (insolvencia, Ley 1116
   de 2006). Es útil para el contenido dirigido a empresas, con baja
   intención de consumo.

### 2.2 Matriz de oportunidades

Volumen: **sin dato** en todas las filas (requiere Keyword Planner o Search
Console). Competencia: observación cualitativa de los resultados.

| # | Palabra clave | Grupo | Intención | Competencia observada | URL que debe posicionarla | Prioridad | Acción |
|---|---|---|---|---|---|---|---|
| 1 | consulta depósitos judiciales por cédula | 7 | Transaccional | PDF oficiales, portal Banco Agrario | `/depositos-judiciales/` | Alta | Ya en title/description; artículo de apoyo A2 |
| 2 | depósitos judiciales por NIT | 7 | Transaccional | Ídem | `/depositos-judiciales/` | Alta | Ídem; artículo A3 (empresas) |
| 3 | depósitos judiciales sin reclamar | 5 | Transaccional-informativa | PDF oficiales, prensa ocasional | `/depositos-judiciales/` | Alta | Ya en title |
| 4 | depósitos judiciales susceptibles de prescripción | 5 | Informativa-transaccional | Oficial (Unidad de Presupuesto) | `/depositos-judiciales/` | Alta | Ya en H1 |
| 5 | qué es un depósito judicial / título judicial | 5 | Informativa | Débil (glosarios, autos) | Artículo A1 | Alta | Escribir |
| 6 | cómo reclamar un depósito judicial | 6 | Informativa-práctica | Débil (autos, fichas de trámite) | Artículo A4 | Alta | Escribir con revisión de abogado |
| 7 | prescripción depósitos judiciales / plazo para reclamar | 6 | Informativa | Corte Suprema, circulares | Artículo A5 | Alta | Escribir (incluye STC15773-2026) |
| 8 | títulos judiciales Banco Agrario consulta | 7 | Informativa | Portal Banco Agrario | Artículo A2 | Alta | Explicar ambas vías de consulta |
| 9 | Ley 1743 de 2014 depósitos judiciales | 6 | Informativa | Gestores normativos | Artículo A5 | Media | Sección del artículo |
| 10 | depósito judicial a favor del demandado | 5 | Informativa | Sin contenido claro | Artículo A6 | Media | Escribir con revisión de abogado |
| 11 | listado depósitos judiciales prescripción | 5 | Informativa | Oficial | Artículo A7 | Media | Cómo leer el inventario |
| 12 | reactivación depósitos judiciales prescritos | 6 | Informativa | Ficha oficial de trámite | Artículo A8 | Media | Verificar el trámite antes de escribir |
| 13 | depósitos judiciales empresas / procesos terminados | 5 | Informativa B2B | Sin contenido | Artículo A3, A9 | Media | Escribir |
| 14 | inteligencia patrimonial | 1 | Marca / categoría | Gestión patrimonial (intención distinta) | `/` y `/nosotros/` | Alta (marca) | Definición estable (§7); no se espera tráfico |
| 15 | Amud Technologies / AmudTech | 1 | Navegacional | Ninguna | `/` | Alta | Ya cubierto; `alternateName` en schema |
| 16 | dinero sin reclamar Colombia | 2 | Informativa | Prensa nacional | Artículo B2 | Media | Guía honesta: qué cubre Amud y qué no |
| 17 | cómo saber si tengo dinero a mi nombre | 2 | Informativa | Prensa | Artículo B2 | Media | Ídem |
| 18 | qué es una acreencia | 3 | Informativa | Glosarios contables | Artículo B3 | Baja | Para empresas |
| 19 | radares de inteligencia patrimonial | 4 | Marca | Ninguna | `/` (#radares) | Media (marca) | Término propio: usarlo igual en todas partes |
| 20 | investigación de bienes / rastreo patrimonial | 2 | Investigar a terceros | Firmas jurídicas | — | **Descartar** | Incompatible con la autoconsulta (D24) |
| 21 | identificación de activos (genérico) | 2 | Contable / forense | Consultoras (PwC) | — | Descartar | Intención distinta |

Grupos: 1 inteligencia patrimonial · 2 detección de dinero y activos ·
3 derechos económicos y acreencias · 4 monitoreo y radares · 5 depósitos
judiciales · 6 reclamación y prescripción · 7 consultas por NIT y cédula.

---

## 3. Arquitectura recomendada

```
/                                   Nivel 1 — Empresa y categoría (inteligencia patrimonial)
│                                   + búsqueda general por NIT o cédula
├── /depositos-judiciales/          Nivel 2 — Radar 1: producto, plazos, reclamación
│   └── /resultado/?nit=            Por consulta — noindex (§8)
├── /<radar-futuro>/                Un slug en español por radar, al mismo nivel
├── /resultados/?nit=               Consolidado por consulta — noindex (§8)
├── /guias/                         Centro de recursos («Artículos»)
│   ├── /guias/categoria/<slug>/    Una categoría por radar (mismo slug) + transversales
│   └── /guias/<slug>/              Artículos
├── /nosotros/                      Entidad: quién es, qué hace, qué no es
├── /politica-de-tratamiento-de-datos-personales/
└── /terminos-y-condiciones/
```

Decisiones:

1. **La home sigue siendo el hub de la categoría.** No se crean páginas
   «Inteligencia patrimonial» ni «Identificación de activos» separadas: sin un
   segundo radar no tendrían contenido propio y competirían con la home.
2. **Cada radar es su propia landing, al mismo nivel.** Registrar un
   `RadarSpec` lo añade a la home, al menú «Soluciones», al footer, al sitemap
   y a la política de indexación (`private_url_names`). Las URL existentes no
   cambian.
3. **Categorías de artículos**: `depositos-judiciales` (mismo slug que el
   radar: activa los enlaces cruzados automáticos) y, cuando tengan tres
   artículos reales, dos transversales: `inteligencia-patrimonial` (categoría
   y conceptos) y `empresas` (áreas financieras y jurídicas). No crear una
   categoría con menos de tres artículos.
4. **Sin página «Metodología» que nombre las fuentes.** La versión anterior
   de este documento la proponía; desde el commit `92791a8` el sitio no revela
   sus fuentes de datos. Los artículos sí pueden explicar el procedimiento
   legal (que es público y está en la ley) sin decir de dónde obtiene Amud
   sus datos.
5. **Sin página para productos que no existen** (D34, regla del propio
   brief).

**Enlaces internos**

| Desde | Hacia | Cómo | Estado |
|---|---|---|---|
| Home (tarjeta del radar, menú Soluciones, footer) | Landing | Automático por registro | Hecho |
| Artículo de la categoría del radar | Landing («Radar relacionado») | Automático por slug de categoría | Hecho |
| Landing («Artículos relacionados») | Artículos de su categoría | Automático | Hecho (se activa al publicar) |
| Artículo | Artículos de su categoría | «Siga leyendo» automático | Hecho |
| Artículo | Otro artículo del mismo grupo | Enlace en el cuerpo, con anchor descriptivo («cómo se calcula el plazo de prescripción»), nunca «haga clic aquí» | Editorial |
| Artículo de categoría | Home | Solo los artículos B (categoría general) | Editorial |

---

## 4. Optimización por página

### 4.1 Home (`/`) — sin cambios de contenido

- Title (55): «Amud Technologies: inteligencia patrimonial en Colombia».
- Description: empresa + qué identifica + consulta gratuita. Correcta.
- H1: «Inteligencia patrimonial para identificar y recuperar dinero, activos y
  derechos económicos». Correcto: define la categoría.
- Schema: `Organization` + `WebSite`. Sin `SearchAction` (Google retiró el
  cuadro de búsqueda de sitelinks y los resultados son `noindex`).
- La home no debe llevar estadísticas ni copy de depósitos (D33): su única
  presencia de depósitos es la tarjeta del radar.

### 4.2 Landing de depósitos (`/depositos-judiciales/`)

- Title (60): «Depósitos judiciales sin reclamar: consulta por NIT o cédula»
  (antes 80 caracteres, cortado en resultados). Sin el sufijo de marca: el
  buscador ya muestra el nombre del sitio sobre el resultado.
- H1: «Depósitos judiciales — Susceptibles de prescripción» (ahora se lee con
  espacio).
- Description: correcta (consulta gratuita, NIT o cédula, Ley 1743 de 2014).
- Schema `Service`: la descripción ahora describe el servicio («Consulta
  gratuita por NIT o cédula de los depósitos judiciales susceptibles de
  prescripción: valor, despacho, periodo, rol procesal y plazo para
  reclamar»).
- Pendiente editorial: una pregunta frecuente sobre «títulos judiciales» como
  sinónimo; la versión anterior la tenía y la landing actual no.
- No ampliar la landing con texto para SEO: la intención informativa larga va
  en los artículos, que enlazan a la landing.

### 4.3 Nosotros (`/nosotros/`) — cambios en el administrador

Campos del CMS (Páginas → Nosotros):

- **Título SEO**: «Amud Technologies: quiénes somos y qué hacemos» (45).
- **Meta description**: «Amud Technologies es una empresa privada e
  independiente de tecnología que identifica dinero, activos y derechos
  económicos para facilitar su recuperación.» (la misma definición del schema
  `Organization`; §7).
- **H1** (título de la página): «Sobre Amud Technologies» en lugar de
  «Nosotros».
- En el cuerpo, sustituir «información dispersa» (regla de copy del sitio) y
  añadir un párrafo «Qué no somos»: no somos una entidad pública ni
  representamos a ninguna; un resultado no confirma que el dinero le
  pertenezca a quien consulta; cualquiera puede reclamar directamente.

### 4.4 Política de datos y Términos — cambios en el administrador

Completar razón social, NIT, domicilio y dirección (o pasarlas a borrador
hasta tenerlos). Con los datos completos, la meta description automática deja
de mostrar marcadores. Revisión jurídica antes de publicar (Ley 1581).

### 4.5 `/guias/` (Artículos)

- Title: «Artículos sobre dinero, activos y depósitos judiciales — Amud
  Technologies»; H1: «Artículos sobre dinero, activos y derechos
  económicos». Se indexa automáticamente al publicar el primer artículo.

---

## 5. Plan editorial

Criterios: cada artículo responde una pregunta real, enlaza a una sola página
de destino, cita la norma o la fuente pública que lo respalda, y nunca
presenta un hallazgo como derecho confirmado. Los marcados ⚖ necesitan
revisión de un abogado antes de publicar (el procedimiento de reclamación
sigue pendiente de validación, `project-context.md` §2). Uno por semana basta.

Orden de publicación por prioridad: A1, A5, A2, A4, A3, A6, B1, A7, B2, A9,
A8, B3, B4, A10, B5.

### Grupo A — Depósitos judiciales (categoría `depositos-judiciales`, enlazan a `/depositos-judiciales/`)

**A1. Qué es un depósito judicial (título judicial) y por qué puede quedar sin reclamar**
- KW principal: qué es un depósito judicial · Secundarias: título judicial, depósito judicial Banco Agrario, depósitos judiciales no reclamados
- Intención: informativa · Objetivo: artículo pilar del grupo; capta la definición y lleva a la consulta
- H2: Qué es un depósito judicial · Depósito judicial y título judicial: el mismo dinero · Por qué se constituyen (embargos, pagos, cauciones, remanentes) · Por qué quedan sin reclamar · Qué pasa si nadie los reclama · Cómo saber si hay depósitos asociados a su número

**A2. Cómo consultar depósitos judiciales por cédula o NIT**
- KW: consulta depósitos judiciales por cédula · Secundarias: por NIT, consultar títulos judiciales, Banco Agrario
- Intención: transaccional-informativa · Objetivo: explicar las vías de consulta y la diferencia entre la consulta de títulos de un proceso y el inventario de depósitos susceptibles de prescripción
- H2: Las dos preguntas distintas que responde una consulta · Consultar ante el juzgado o el Banco Agrario · Consultar si aparece en el inventario de prescripción · Qué datos se necesitan · Qué muestra y qué no muestra un resultado
- Verificar los pasos y cualquier costo del portal del Banco Agrario antes de citarlos.

**A3. Depósitos judiciales a favor de empresas: cómo revisar por NIT**
- KW: depósitos judiciales por NIT · Secundarias: depósitos judiciales empresas, dinero en procesos judiciales terminados
- Intención: informativa B2B · Objetivo: público de tesorería, cartera y áreas jurídicas
- H2: Por qué una empresa puede tener depósitos sin reclamar · NIT con y sin dígito de verificación · Demandante o demandado: qué indica cada rol · Qué revisar antes de reclamar

**A4. Cómo reclamar un depósito judicial: pasos ante el despacho** ⚖
- KW: cómo reclamar un depósito judicial · Secundarias: solicitud de entrega de títulos, pago con abono a cuenta, plazo de 20 días hábiles
- Intención: práctica · Objetivo: el contenido con más intención de acción; enlaza a la landing (y a los servicios que muestra)
- H2: Antes de reclamar: confirmar el proceso y el rol · Ante quién se presenta · Qué documentos suelen pedirse · Plazos · Si el depósito ya figura como prescrito

**A5. ¿Cuándo prescriben los depósitos judiciales? Plazos de 2, 3 y 10 años** ⚖
- KW: prescripción depósitos judiciales · Secundarias: plazo para reclamar depósitos judiciales, Ley 1743 de 2014, Acuerdo PCSJA21-11731, prescripción no automática
- Intención: informativa · Objetivo: autoridad normativa y frescura (STC15773-2026)
- H2: El marco legal (Ley 1743 de 2014, Ley 270 de 1996 arts. 192A y 192B) · Depósitos no reclamados: 2 y 3 años · Depósitos en condición especial: 10 años · La publicación del inventario y los 20 días hábiles · La prescripción no es automática: STC15773-2026 · Qué hacer si el plazo ya venció

**A6. Aparezco como demandado en un depósito judicial: ¿el dinero puede ser mío?** ⚖
- KW: depósito judicial a favor del demandado · Secundarias: remanentes, levantamiento de embargo, rol procesal
- Intención: informativa · Objetivo: resolver la duda más frecuente que deja un resultado (rol procesal ≠ titularidad, §3 de `project-context.md`)
- H2: Rol procesal no es titularidad · Casos en que el dinero es del demandado · Casos en que es del demandante o de un tercero · Cómo verificarlo

**A7. Cómo leer el inventario de depósitos susceptibles de prescripción**
- KW: listado depósitos judiciales prescripción · Secundarias: cuenta judicial, despacho, seccional
- Intención: práctica · Objetivo: abogados y contadores
- H2: Qué contiene cada fila · Qué no contiene (radicado, nombres) · Por qué un mismo número puede aparecer varias veces · Por qué casi ningún depósito reaparece en la publicación siguiente

**A8. Depósitos judiciales prescritos: ¿se pueden reactivar?** ⚖
- KW: reactivación depósitos judiciales prescritos · Intención: informativa · Verificar el trámite y su norma antes de escribir; si no se puede verificar, no publicar.

**A9. Procesos terminados con dinero sin retirar: lista de revisión para áreas jurídicas**
- KW: depósitos judiciales procesos terminados · Intención: B2B · H2: Por qué ocurre · Qué revisar en cada proceso · Quién debe solicitar la entrega · Cada cuánto revisar

**A10. Lo que cambia en cada nueva publicación semestral** (recurrente)
- KW: depósitos judiciales [semestre] · Intención: noticiosa · Solo cifras agregadas del propio corpus, con fecha de corte; nunca registros individuales ni nombres. Sin nombrar la fuente de los datos (§3, decisión 4).

### Grupo B — Inteligencia patrimonial y categoría (categoría `inteligencia-patrimonial`, enlazan a `/`)

**B1. Qué es la inteligencia patrimonial (y qué no es)**
- KW: inteligencia patrimonial · Secundarias: radares de inteligencia patrimonial, identificación de dinero y derechos económicos
- Intención: definición de marca · Objetivo: fijar el significado del término ligado a Amud frente al uso como «gestión patrimonial»
- H2: Una definición · En qué se diferencia de la gestión patrimonial y de la investigación de bienes · Qué es un radar · Qué hace y qué no hace un resultado

**B2. Dinero sin reclamar en Colombia: tipos, quién lo administra y cómo consultarlo**
- KW: dinero sin reclamar Colombia · Secundarias: cómo saber si tengo dinero a mi nombre
- Intención: informativa · Objetivo: guía honesta; incluye fuentes que Amud **no** cubre, con enlace a la entidad, e indica qué cubre cada radar. Verificar cada fuente y norma antes de publicar.

**B3. Qué es una acreencia y cómo identificar las que están a su favor**
- KW: qué es una acreencia · Secundarias: acreencias a favor, derechos económicos, acreedor y deudor
- Intención: informativa · Público: empresas

**B4. Por qué el dinero se pierde por falta de información y no de derecho**
- KW: derechos económicos no reclamados · Intención: liderazgo de opinión · Objetivo: explicar la tesis de Amud con el ejemplo de los depósitos (cifras agregadas propias)

**B5. Cómo procesar información pública dispersa en formatos que cambian**
- KW: análisis de datos públicos · Intención: técnica / marca empleadora · Objetivo: credibilidad técnica sin revelar fuentes ni métodos propietarios

---

## 6. Implementación (2026-12-10)

### 6.1 Cambios en el código

| Cambio | Archivos |
|---|---|
| Espacio antes del subtítulo de bloque en el H1 de la landing y en el H3 de la tarjeta del radar (home y `/resultados/`): el texto extraído ya no une «judicialesSusceptibles». Sin cambio visual (el subtítulo es `display: block`) | `judicial_deposits/templates/judicial_deposits/index.html`, `_card.html`, `_results_row.html` |
| Title de la landing de 80 a 60 caracteres | `judicial_deposits/views.py` |
| `Service.description` describe el servicio, no el dinero | `judicial_deposits/views.py` |
| Meta description de respaldo del CMS sin el contenido de las tablas (+ test) | `cms/views.py`, `cms/tests.py` |
| `/guias/`: title y H1 «Artículos…» (D36) | `cms/views.py`, `cms/templates/cms/article_list.html` |

Validado: 152 tests de Django y 127 del pipeline en verde, `ruff check`
limpio, JSON-LD de la landing y la home parseado. No se cambió ninguna URL,
flujo de consulta, lógica de negocio ni estilo.

### 6.2 Pendientes que no son código

| # | Tarea | Responsable |
|---|---|---|
| 1 | Completar Política de datos y Términos (o pasarlos a borrador) | Empresa + abogado |
| 2 | Nosotros: título SEO, meta description, H1 y párrafo «Qué no somos» (§4.3) | Admin del CMS |
| 3 | Search Console: verificar el dominio (DNS), enviar el sitemap | Acceso a Google y al DNS |
| 4 | Regla del listener HTTP del balanceador: redirigir a `https://#{host}/#{path}?#{query}` sin el puerto | AWS |
| 5 | Imagen Open Graph 1200×630 | Diseño |
| 6 | Perfil de la empresa completo (NIT, dirección) y perfiles oficiales (LinkedIn) para `sameAs` | Empresa |

---

## 7. Motores de búsqueda con IA

Lo que sirve, por orden de efecto esperado:

1. **Una definición estable de la entidad, idéntica en todas partes**:
   «Amud Technologies es una empresa privada e independiente de tecnología
   que identifica dinero, activos y derechos económicos para facilitar su
   recuperación.» Hoy está en el schema `Organization` y en el footer; falta
   en Nosotros (§4.3) y en los perfiles externos.
2. **Qué no es Amud**, dicho explícitamente (no es una entidad pública; un
   resultado no confirma la titularidad; se puede reclamar sin
   intermediarios).
3. **Contenido normativo verificable y fechado** (A5 con la STC15773-2026,
   A4, A7): lo que un motor cita cuando responde «cuándo prescribe un depósito
   judicial».
4. **Cifras agregadas propias con fecha de corte** (A10, B4): la razón por la
   que un motor citaría a Amud y no a una página genérica.
5. **Menciones externas consistentes** (prensa, directorios, LinkedIn) con el
   mismo nombre y descripción; añadirlas a `sameAs` cuando existan.

No implementado, a propósito: `llms.txt` (ningún motor principal ha
confirmado que lo use), `FAQPage` (Google solo muestra ese resultado
enriquecido a sitios gubernamentales y de salud; las preguntas ya están en
HTML legible). robots.txt no bloquea a los rastreadores de IA; excluir alguno
sería una decisión de negocio.

---

## 8. Política de indexación de las páginas por consulta

Aplica a `/resultados/?nit=…` y a la página por consulta de cada radar
(`/depositos-judiciales/resultado/?nit=…`), declarada en
`RadarSpec.private_url_names`. Implementada en `home/middleware.py`.

| Regla | Por qué |
|---|---|
| **No se bloquean en robots.txt** | Una URL bloqueada nunca se rastrea, así que su `noindex` nunca se lee, y una URL bloqueada que alguien enlace puede indexarse sin contenido, con el número de identificación en la URL |
| **Cabecera `X-Robots-Tag: noindex, nofollow, noarchive` en toda respuesta de esas rutas** (resultados, redirecciones, errores) | Cubre también las respuestas que no son HTML; las rutas salen del registro de radares, así que un radar nuevo queda cubierto al registrarse |
| **Meta `robots` `noindex,nofollow`** en las plantillas | Redundancia con la cabecera |
| **Sin canonical** | Una página que no se indexa no debe proponer una URL canónica con un número de identificación |
| **URL sin parámetro → redirección** (`/resultados/` → `/`, `/depositos-judiciales/resultado/` → la landing) | No existe una versión «vacía» que indexar |
| **Fuera del sitemap** | Solo se listan páginas públicas |
| **No se enlazan desde páginas públicas** | Los únicos enlaces a resultados los genera el formulario (GET) |

Las páginas comerciales (home, landings, artículos, páginas del CMS) no
llevan `noindex`. Excepciones: borradores vistos por el personal, el 404 y
`/guias/` mientras no tenga artículos publicados.

Verificado en producción el 2026-12-10: las dos rutas responden con la
cabecera (con y sin parámetro), sin canonical, con meta `noindex`; la home y
la landing sin `noindex` y con canonical.

---

## 9. Medición

### 9.1 Search Console (primero, sin costo ni impacto en privacidad)

Verificar la propiedad de dominio por DNS y enviar `/sitemap.xml`. Grupos de
páginas para los informes: **marca/categoría** (`/`, `/nosotros/`),
**producto** (`/depositos-judiciales/`), **contenido** (`/guias/…`).

### 9.2 GA4 (requiere una decisión de privacidad antes de instalarlo)

No se instaló: necesita un ID de medición y una decisión sobre cookies (art. 41
de la política de datos). Requisitos si se instala:

- **Nunca enviar el número consultado.** Las URL `/resultados/?nit=…` y
  `/depositos-judiciales/resultado/?nit=…` llevan el número en la query:
  enviar `page_location` sin el parámetro `nit` (en el código, no solo con un
  filtro de GA4, que se aplica después de recibir el dato).
- Evento `search` (consulta enviada) con `search_scope` (general / radar) y
  la página de origen, sin el número.
- Evento `generate_lead` en los clics a WhatsApp («Conversar con Amud», el del
  footer), con la página de origen.

### 9.3 Indicadores

| Indicador | Fuente | Lectura |
|---|---|---|
| Impresiones y clics orgánicos | Search Console | Por grupo de páginas (§9.1) |
| Posición media y CTR | Search Console | Por página; CTR bajo con buena posición = revisar title/description |
| Palabras clave con impresiones (1–3, 4–10, 11–20) | Search Console | Por grupo de la matriz (§2.2) |
| Tráfico orgánico por landing | GA4 | Sesiones con medio «organic» por página de entrada |
| Consultas iniciadas desde orgánico | GA4 (`search`) | **Indicador principal de producto**: visitas que consultan |
| Contactos desde orgánico | GA4 (`generate_lead`) | **Indicador comercial**: conversaciones iniciadas, no visitas |
| Core Web Vitals de campo | Search Console / PageSpeed | Móvil primero |

Una visita no es un resultado: el informe mensual empieza por consultas y
contactos desde orgánico, no por sesiones.

---

## 10. Hoja de ruta

**Críticas (impiden confiar en el sitio o medirlo)**
1. Completar Política de datos y Términos, o pasarlos a borrador (§4.4).
2. Search Console: verificación por DNS y sitemap (§9.1).

**Alta prioridad (páginas principales)**
3. Desplegar los cambios de §6.1.
4. Nosotros en el CMS (§4.3).
5. Publicar A1, A5, A2 y A4: abren el centro de recursos y activan los
   enlaces landing ↔ artículos.
6. Redirección HTTP sin `:443` (§6.2).

**Media prioridad (autoridad temática)**
7. A3, A6, B1, A7, B2, A9 (un artículo por semana).
8. Imagen Open Graph; pregunta frecuente «títulos judiciales» en la landing.
9. Decidir e instalar GA4 con los requisitos de §9.2.
10. HSTS empezando con un valor bajo.

**Largo plazo**
11. A8, B3, B4, A10 (recurrente cada semestre), B5.
12. Categorías transversales cuando tengan tres artículos.
13. Menciones externas (prensa jurídica y económica con las cifras de A10) y
    `sameAs`.
14. Revisión trimestral con datos de Search Console: titles con CTR bajo,
    consultas con impresiones sin página propia (nuevos artículos).
15. Cada radar nuevo: landing propia, categoría de artículos con su slug y
    sus términos de producto solo en su landing.

---

Fuentes consultadas para §2 (2026-12-10): Corte Suprema de Justicia,
comunicado sobre la STC15773-2026
(cortesuprema.gov.co/la-prescripcion-de-los-depositos-judiciales-no-es-automatica-y-exige-oportunidad-real-de-reclamacion-sala-de-casacion-civil-agraria-y-rural/);
Rama Judicial, Unidad de Presupuesto, preguntas frecuentes y depósitos
judiciales Ley 1743 (ramajudicial.gov.co/web/unidad-de-presupuesto); resultados
de búsqueda para las consultas de la matriz.
