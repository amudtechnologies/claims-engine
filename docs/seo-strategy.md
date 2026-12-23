# Estrategia SEO — Amud Technologies

Fecha: 2026-12-23. Reemplaza la estrategia del 2026-12-10, que usaba
«inteligencia patrimonial» como término de marca (retirado). Parte de la
auditoría (`docs/seo-audit.md`) y de las decisiones tomadas sobre ella:

1. El seguimiento de procesos judiciales se nombra dentro de la capa
   «Monitoreo», sin página propia.
2. El término principal de la empresa es **«derechos económicos»**.
3. Search Console no está configurado.
4. Las páginas legales se dejan como están (en construcción).

Implementado el 2026-12-23 (ver «Estado»). Todo texto sale del sitio
visible; ninguna palabra clave tiene volumen medido (son hipótesis hasta
tener Search Console).

---

# Etapa 2 — Estrategia

## 1. Posicionamiento de la empresa

**Definición estable de la entidad** (la misma en el schema `Organization`,
la description por defecto y la de Nosotros):

> Amud Technologies es una empresa privada e independiente que monitorea,
> identifica y analiza derechos económicos dispersos en registros,
> publicaciones y procesos, y facilita que se hagan efectivos.

Por qué así:
- Los cuatro verbos son las cuatro capas visibles en Nosotros (Monitoreo,
  Identificación, Análisis, Gestión); «facilita que se hagan efectivos» es la
  frase literal del párrafo de Nosotros.
- «Empresa privada e independiente» es el aviso que el sitio repite en todas
  las páginas: es lo que la distingue de una entidad pública.
- «Dispersos en registros, publicaciones y procesos» sale del mismo párrafo
  de Nosotros: dice dónde están esos derechos sin dar a entender que Amud
  solo identifica depósitos judiciales.
- No dice «tecnología», «plataforma» ni «inteligencia patrimonial»; tampoco
  automatización ni tiempo real.

**Lo que distingue a Amud** (para la description y el schema, no como bloque
nuevo): no es una entidad del Estado; no es un despacho de abogados ni una
cobranza (identifica y analiza antes de gestionar); no es solo un buscador
(monitorea y gestiona). Todo esto ya está en el sitio y no requiere texto
nuevo.

## 2. Categorías semánticas

| Categoría | Término visible que la sostiene | Página principal |
|---|---|---|
| Derechos económicos (la empresa) | «Inteligencia sobre derechos económicos», «derechos económicos» | `/nosotros/` |
| Consulta por NIT o cédula (buscador general) | «Identifique recursos que podrían pertenecerle», «Consulta gratuita», «Sin registro» | `/` |
| Depósitos judiciales y títulos judiciales | «Depósitos judiciales», «Susceptibles de prescripción», «título judicial» | `/depositos-judiciales/` |
| Seguimiento de procesos judiciales | Capa «Monitoreo» (texto a ajustar, §P2) | `/nosotros/` |
| Análisis de información judicial y económica | Capa «Análisis», cifras y gráficos de la landing | `/nosotros/`, `/depositos-judiciales/` |

«Recursos» se mantiene en la home (es su H1), pero los metadatos de la
empresa usan siempre «derechos económicos».

## 3. Palabras clave por página e intención (hipótesis)

| Página | Principal | Secundarias | Intención |
|---|---|---|---|
| `/` | consulta por NIT o cédula de derechos económicos | Amud Technologies; AmudTech; consultar si tengo dinero a mi nombre | Navegacional, identificación |
| `/nosotros/` | derechos económicos | seguimiento de procesos judiciales; análisis de información judicial; recuperación de derechos económicos | Empresa, monitoreo, análisis |
| `/depositos-judiciales/` | consulta de depósitos judiciales por NIT o cédula | títulos judiciales; depósitos judiciales sin reclamar; depósitos judiciales susceptibles de prescripción; prescripción de depósitos judiciales; Ley 1743 de 2014 | Consulta, identificación, recuperación |

Descartadas: «inteligencia patrimonial» (por decisión), «investigación de
bienes» y «rastreo patrimonial» (investigar a terceros, incompatible con la
autoconsulta, D24), «vigilancia judicial» a secas (en Colombia nombra también
un trámite ante los Consejos Seccionales: intención ambigua).

Las búsquedas informativas («qué es un depósito judicial», «cómo reclamar un
depósito judicial», «prescripción de depósitos judiciales») son de
artículos. `/guias/` está vacío; el plan editorial es un trabajo aparte y no
forma parte de esta propuesta.

## 4. Arquitectura

```
/                         buscador general (marca)
├── /nosotros/            la empresa: derechos económicos, radares, capas
│   └── #soluciones       radares → /depositos-judiciales/
└── /depositos-judiciales/  radar (contenido principal del sitio)
```

Sin páginas nuevas. La landing es la página fuerte; Nosotros sostiene la
entidad y las categorías D y E; la home sostiene la marca.

## 5. Indexación

| URL | Política |
|---|---|
| `/`, `/nosotros/`, `/depositos-judiciales/` | Indexar, en el sitemap, canonical absoluto a `https://www.amudtech.com` |
| Legales | Sin cambios (decisión 4). Siguen indexables y en el sitemap; los marcadores sin completar («[NIT]», «[Día, mes y año]») quedan visibles en Google mientras tanto |
| `/guias/` | `noindex` mientras esté vacío (sin cambios) |
| `/resultados/?nit=…`, `/depositos-judiciales/resultado/?nit=…` | Sin cambios: `noindex, nofollow, noarchive` (cabecera + meta), sin canonical, fuera del sitemap, rastreables para que el `noindex` se lea |
| Host de Elastic Beanstalk | Redirección 301 a `www.amudtech.com` |
| `amudtech.com` (sin www) | Redirección 301 conservando la ruta (DNS/registrador) |

## 6. Enlaces internos

- **Landing → Nosotros**: hoy solo el nav. Añadir «Conozca Amud →» bajo el
  recuadro «¿Qué aporta Amud?», el mismo enlace que ya usan la home y la
  página de detalle. Es el único enlace nuevo propuesto.
- Nosotros → landing: la tarjeta del radar ya enlaza con todo su contenido
  como texto («Depósitos judiciales… Susceptibles de prescripción…»). Sin
  cambios.
- Home → landing: desplegable «Soluciones». Sin cambios (D45: la home es
  solo la búsqueda).

## 7. SEO técnico

| # | Cambio | Dónde | Quién |
|---|---|---|---|
| T1 | Host canónico fijo (`SITE_URL = https://www.amudtech.com`) para canonical, `og:url`, `@id` del schema, robots.txt y sitemap | Código | Yo |
| T2 | 301 del host de Elastic Beanstalk a `www` | Código (middleware, solo para ese host exacto, sin tocar los health checks) | Yo |
| T3 | `amudtech.com/<ruta>` → `www.amudtech.com/<ruta>` | Registrador (reenvío con ruta) o DNS en Route 53 | Usted |
| T4 | Quitar `:443` de la redirección http → https | Regla del listener HTTP del balanceador | Yo, con su visto bueno (cambio de infraestructura) |
| T5 | Search Console: propiedad de dominio (registro TXT en el DNS), enviar `sitemap.xml`, inspeccionar las tres URLs principales | Google + DNS | Usted (yo preparo los pasos) |
| T6 | `Strict-Transport-Security` (empezar con 1 día, subir después) | Settings de Django | Yo |
| T7 | El `<h2>` del pie («No deje que sus derechos…») pasa a `<p>` con la misma clase | `base.html` | Yo (sin cambio visual) |
| T8 | H1 de la landing legible como texto: separador oculto entre «Depósitos judiciales» y «Susceptibles de prescripción» | Plantilla (`visually-hidden`, sin cambio visual) | Yo |
| T9 | Imagen Open Graph 1200×630 y `twitter:card` `summary_large_image` | Diseño + `base.html` | Diseño primero (usted aprueba) |

Reevaluado y **sin cambio**: el breadcrumb a `/nosotros/#soluciones` (Google
acepta URLs con fragmento en `BreadcrumbList`), `lastmod` en el sitemap
(efecto mínimo), `FAQPage` (Google solo lo muestra a sitios de gobierno y
salud) y `SearchAction` (Google retiró el cuadro de búsqueda de sitelinks).

---

# Etapa 3 — Propuesta por página

## P1. Home — `/`

| Elemento | Actual | Propuesto |
|---|---|---|
| Objetivo | — | Marca y buscador general |
| Title | Amud Technologies: inteligencia patrimonial en Colombia | **Amud Technologies - Consulta de derechos económicos por NIT o cédula** |
| Meta description | Inteligencia patrimonial en Colombia: identificamos dinero, activos y derechos económicos… | **Consulte gratis y sin registro, con un NIT o una cédula, si existen derechos económicos a su favor. Amud Technologies es una empresa privada e independiente.** |
| H1 | Identifique recursos que podrían pertenecerle | Sin cambio |
| H2 | — | Sin cambio (D45) |
| Texto visible | — | Sin cambio |
| Schema | `WebSite` | `WebSite` + `description` (la definición del §1) |
| Indexación | Indexable | Sin cambio |
| Enlaces | Nav, «Conozca Amud →» | Sin cambio |

No menciona depósitos judiciales: la home no es de un radar.

## P2. Nosotros — `/nosotros/`

| Elemento | Actual | Propuesto |
|---|---|---|
| Objetivo | — | La entidad; categorías D (seguimiento judicial) y E (análisis) |
| Title | Nosotros - Amud Technologies | **Inteligencia sobre derechos económicos - Amud Technologies** (igual al H1) |
| Meta description | Amud Technologies monitorea, identifica, analiza y gestiona derechos económicos: sus soluciones, los problemas que resuelve y cómo trabaja. | **Empresa privada e independiente que monitorea, identifica y analiza derechos económicos dispersos en registros, publicaciones y procesos, y facilita que se hagan efectivos.** |
| H1 | Inteligencia sobre derechos económicos | Sin cambio |
| H2 | Radares · Derechos económicos que se pierden… · Cuatro capas… · Identifique recursos… | Sin cambio |
| Schema | Solo `Organization` (global) | `AboutPage` con `mainEntity` → `Organization` |

**Texto visible — capa «Monitoreo»** (decisión 1; la capa también aparece en
la página de detalle, que comparte la plantilla):

- Actual: «Detección anticipada de situaciones, recursos y oportunidades
  económicas, y de los riesgos de perderlos, sobre las fuentes y los
  procesos que cada caso requiere.»
- Propuesto: **«Detección anticipada de situaciones, recursos y
  oportunidades económicas, y de los riesgos de perderlos, sobre las fuentes
  que cada caso requiere, y seguimiento de procesos judiciales y de sus
  actuaciones.»**

Sin «automático», «en tiempo real» ni «alertas» (D30/D31).

**Texto visible — capa «Análisis»** (categoría E):

- Actual: «Métricas, comparaciones y contexto que permiten ver dónde se
  concentra el valor, cómo evoluciona y qué hallazgos merecen atención
  primero.»
- Propuesto: **«Métricas, comparaciones y contexto sobre la información
  judicial y económica, que permiten ver dónde se concentra el valor, cómo
  evoluciona y qué hallazgos merecen atención primero.»**

## P3. Depósitos judiciales — `/depositos-judiciales/`

| Elemento | Actual | Propuesto |
|---|---|---|
| Objetivo | — | Consulta de depósitos y títulos judiciales por NIT o cédula |
| Title | Depósitos judiciales sin reclamar: consulta por NIT o cédula | **Consulta de depósitos judiciales por NIT o cédula - Amud Technologies** |
| Meta description | Consulte gratis por NIT o cédula si figura en depósitos judiciales susceptibles de prescripción. Plazos de la Ley 1743 de 2014 y cómo presentar la reclamación. | **Consulte gratis y sin registro si un NIT o una cédula figura en depósitos judiciales sin reclamar, susceptibles de prescripción. Plazos de la Ley 1743 de 2014.** |
| H1 | Depósitos judiciales Susceptibles de prescripción | Mismo texto visible; separador oculto (T8): se lee «Depósitos judiciales: susceptibles de prescripción» |
| H2 | Último periodo · De la terminación del proceso a la prescripción · Depósitos identificados a la fecha · Evolución por año · Distribución · Puede reclamar… · Antes de consultar · Consultar un número | Sin cambio |
| Schema | `Service` + `BreadcrumbList` | `Service` con `serviceType` «Consulta de depósitos judiciales» y `alternateName` «Consulta de títulos judiciales»; `BreadcrumbList` sin cambio |
| Indexación | Indexable | Sin cambio |

**Texto visible — entradilla** (para cubrir «títulos judiciales», el término
de uso común, sin bloque nuevo):

- Actual: «Sumas consignadas a órdenes de un despacho judicial en el marco de
  un proceso.»
- Propuesto: **«Sumas consignadas a órdenes de un despacho judicial en el
  marco de un proceso, también llamadas títulos judiciales.»**

**Enlace interno**: «Conozca Amud →» bajo «¿Qué aporta Amud?» (§6).

Se quita «y cómo presentar la reclamación» de la description: la página dice
ante quién se reclama, pero no explica el trámite.

## P4. Legales — `/terminos-y-condiciones/`, `/politica-de-tratamiento-de-datos/`

Sin cambios (decisión 4). Cuando se completen: llenar el campo «meta
description» de cada documento en el administrador, quitar los `<h2>`
vacíos de los Términos y pasar los capítulos de la Política a `<h2>`.

## P5. Páginas por consulta, `/guias/`, 404

Sin cambios.

## P6. Global — `base.html` y schema `Organization`

| Elemento | Actual | Propuesto |
|---|---|---|
| Description por defecto | Amud Technologies identifica dinero, activos y derechos económicos que podrían pertenecerle, con el fin de facilitar su recuperación. | La definición del §1 |
| `Organization.description` | …empresa privada e independiente de tecnología que identifica dinero, activos y derechos económicos para facilitar su recuperación. | La definición del §1 |
| `Organization.legalName` | — | Amud Technologies S.A.S. |
| `Organization.knowsAbout` | Inteligencia patrimonial, Depósitos judiciales, Prescripción de depósitos judiciales, Recuperación de activos | Derechos económicos, Depósitos judiciales, Títulos judiciales, Prescripción de depósitos judiciales, Seguimiento de procesos judiciales, Análisis de información judicial |
| `Organization.contactPoint` | — | El correo del perfil de la empresa (ya visible en el pie) |
| `sameAs` | — | Cuando existan perfiles oficiales (LinkedIn u otros) |

---

## Host canónico

`DJANGO_CANONICAL_HOST` (producción: `www.amudtech.com`). Todo host con
nombre distinto que llegue a la app —el CNAME de Elastic Beanstalk, el
dominio sin `www` si algún día apunta al balanceador— recibe un 301 al
canónico con la misma ruta y consulta (`home.middleware.CanonicalHostMiddleware`).
Los hosts IP (health checks del balanceador) pasan sin redirección. Como
canonical, `og:url`, los `@id` del schema, robots.txt y el sitemap leen el
host de la petición, solo pueden nombrar el canónico.

## Páginas por consulta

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

## Estado (2026-12-23)

Implementado en el código: P1, P2, P3 (incluido «Conozca Amud →» en la
landing), P6, T1 y T2 (host canónico), T6 (HSTS, `DJANGO_HSTS_SECONDS`,
86.400 s por defecto en producción), T7, T8 y T9 (imagen social
`static/img/og-image.png`, generada desde `docs/og-image/og-image.html`,
aprobada el 2026-12-23).

Pendiente, fuera del código:

| # | Tarea | Responsable |
|---|---|---|
| T3 | `amudtech.com/<ruta>` → `www.amudtech.com/<ruta>` (reenvío con ruta en el registrador, o DNS en Route 53 con alias al balanceador) | Empresa |
| T4 | Quitar `:443` de la redirección http → https (listener HTTP del balanceador) | Infraestructura, con visto bueno |
| T5 | Search Console: propiedad de tipo dominio verificada con un registro TXT, enviar `https://www.amudtech.com/sitemap.xml`, inspeccionar `/`, `/nosotros/` y `/depositos-judiciales/` | Empresa |
| — | Legales: completar los marcadores; después, meta description en el administrador, quitar los `<h2>` vacíos de los Términos, capítulos de la Política en `<h2>` | Empresa + abogado |
| — | `sameAs` del schema cuando existan perfiles oficiales | Empresa |
| — | Artículos (`/guias/`): plan editorial aparte, sin «inteligencia patrimonial» | Pendiente de decisión |
