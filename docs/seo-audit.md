# Auditoría SEO — Amud Technologies (Etapa 1)

Fecha: 2026-12-23. Medido en producción (`https://www.amudtech.com`, versión
desplegada `378119c`) y en el código del proyecto (`web/`). Sin cambios en el
sitio.

Fuentes: HTML servido por producción (curl, sin JavaScript: el contenido no
depende de JS), cabeceras HTTP, `robots.txt`, `sitemap.xml`, plantillas y
vistas de Django, y una revisión de resultados de búsqueda (búsqueda web,
2026-12-23). **No hay datos de Search Console, Keyword Planner ni Core Web
Vitals de campo**: ningún volumen, posición ni dificultad de este informe es
un dato; las palabras clave son hipótesis.

`docs/seo-strategy.md` (2026-12-10) se trató como objeto de auditoría, no
como referencia (ver §5.6).

---

## 1. Inventario de URLs

### 1.1 Páginas públicas

| URL | Estado | Indexable | En sitemap | Canonical | Función |
|---|---|---|---|---|---|
| `/` | 200 | Sí | Sí (1.0) | Propio | Buscador general (H1 + campo de búsqueda) |
| `/nosotros/` | 200 | Sí | Sí (0.6) | Propio | Empresa: quiénes somos, soluciones, problemas, cuatro capas |
| `/depositos-judiciales/` | 200 | Sí | Sí (0.9) | Propio | Landing del radar de depósitos judiciales |
| `/terminos-y-condiciones/` | 200 | Sí | Sí (0.3) | Propio | Documento legal |
| `/politica-de-tratamiento-de-datos/` | 200 | Sí | Sí (0.3) | Propio | Documento legal |
| `/guias/` | 200 | No (`noindex,follow`: no hay artículos publicados) | No | Propio | Artículos (vacío) |

### 1.2 Páginas por consulta (datos de una persona o empresa)

| URL | Estado | Indexación |
|---|---|---|
| `/resultados/?nit=…` | 200 | `X-Robots-Tag: noindex, nofollow, noarchive` + meta `noindex,nofollow`, sin canonical |
| `/depositos-judiciales/resultado/?nit=…` | 200 | Ídem |
| `/resultados/` (sin parámetro) | 302 → `/` | Cabecera `noindex` |
| `/depositos-judiciales/resultado/` (sin parámetro) | 302 → landing | Cabecera `noindex` |

### 1.3 Redirecciones, errores y hosts

| Petición | Respuesta | Valoración |
|---|---|---|
| `/radares/` | 301 → `/nosotros/#soluciones` | Correcta |
| `/nosotros` (sin barra) | 301 → `/nosotros/` | Correcta |
| `http://www.amudtech.com/…` | 301 → `https://www.amudtech.com:443/…` | Funciona, pero el `:443` en `Location` es innecesario (pendiente desde 2026-12-10) |
| `https://amudtech.com/` | 301 → `https://www.amudtech.com/` | Correcta |
| `https://amudtech.com/nosotros/` (y cualquier ruta interna) | **404** del servicio de reenvío del registrador, no de la app | **Problema**: todo enlace sin `www` a una página interna se pierde |
| `http://amudtech.com/…` | **404** | Ídem |
| `https://claims-engine-web.us-east-1.elasticbeanstalk.com/…` | **200, con canonical a ese mismo host** | **Problema**: host duplicado completo e indexable |
| `/ruta-inexistente/` | 404, `noindex,follow` | Correcta |
| `/management/` | Bloqueado en robots.txt | Correcta |

---

## 2. Contenido visible

### 2.1 Cómo se describe hoy Amud (texto literal del sitio)

- **Home:** «Identifique recursos que podrían pertenecerle» / «Explore las
  posibilidades de recuperarlos.» Consulta gratuita, sin registro, NIT (con o
  sin dígito de verificación) o cédula. Nada más en el cuerpo.
- **Nosotros:** «Inteligencia sobre derechos económicos». «Existen activos,
  acreencias y derechos económicos a favor de personas y organizaciones que
  permanecen sin identificar porque están dispersos en registros,
  publicaciones y procesos. Amud los encuentra, los hace visibles y facilita
  que se hagan efectivos, integrando capacidad tecnológica, analítica y
  operativa.» Empresa privada e independiente. Radares («una solución de Amud
  dedicada a un tipo específico de derecho económico: lo monitorea, lo
  identifica y permite consultarlo por NIT o cédula»). Cuatro problemas
  (información dispersa, plazos que vencen, seguimiento difícil de sostener,
  del hallazgo al resultado). Cuatro capas: Monitoreo, Identificación,
  Análisis, Gestión.
- **Landing de depósitos:** qué es un depósito judicial, el último periodo
  publicado (2026-2: 65.618 depósitos, 1.463 despachos, $35.784 millones,
  plazo vencido el 17/10/2026), el marco legal (Ley 1743 de 2014, Acuerdo
  PCSJA21-11731 de 2021), cifras acumuladas (2.882.420 depósitos, 4.598
  despachos, $970.428 millones, 2018–2026), «Puede reclamar sus derechos
  directamente y sin costo», «¿Qué aporta Amud?» y seis preguntas frecuentes.
- **Pie (todas las páginas salvo home, resultados y detalle):** «No deje que
  sus derechos económicos queden sin reclamar. Hay dinero, activos y derechos
  que pueden pasar inadvertidos o quedar sin recuperar.»

### 2.2 Productos y capacidades: qué existe y qué se presenta

| Área del brief | En el sitio hoy | Estado real |
|---|---|---|
| A. Empresa | Nosotros + schema `Organization` | Existe |
| B. Buscador general | Home + `/resultados/` | **Existe y funciona** (consulta todos los radares activos; hoy solo uno) |
| C. Radar de depósitos judiciales | Landing + página de detalle | **Existe y funciona** |
| D. Monitoreo de casos judiciales | Solo como problema («Vigilar procesos y actuaciones caso por caso…») y como capa «Monitoreo» (texto genérico, sin la palabra «judicial») | **Servicio prestado por personas** (confirmado el 2026-12-17), **sin página, sin herramienta en el sitio**. Nada en el sitio lo nombra como «seguimiento de procesos judiciales» |
| E. Monitoreo, análisis e inteligencia de datos | Capas Monitoreo / Identificación / Análisis / Gestión; las cifras y gráficos de la landing son una muestra real de análisis | Análisis: demostrado en la landing y en el detalle. Monitoreo: servicio, nunca automático ni con alertas (D30/D31) |

---

## 3. Diagnóstico SEO técnico

### 3.1 Lo que está bien

- HTTPS, `lang="es-CO"`, `og:locale` `es_CO`, viewport móvil.
- Contenido renderizado en servidor: todo el texto está en el HTML sin JS.
- Un solo H1 por página.
- Canonical propio en las páginas indexables; los parámetros (`?utm_…`)
  canonicalizan a la URL limpia.
- Páginas por consulta bien protegidas (§1.2): cabecera + meta, sin
  canonical, fuera del sitemap, no bloqueadas en robots.txt (para que el
  `noindex` se lea). Límite de consultas por cliente (D39).
- robots.txt mínimo y correcto; no bloquea páginas importantes ni
  rastreadores de IA.
- Estáticos con hash, `immutable`, gzip; fuentes alojadas en el sitio; JS
  `defer`; sin imágenes rasterizadas en el contenido.
- Tiempo de respuesta: home 0,4 s, Nosotros 0,5–0,6 s, landing 0,6 s,
  páginas por consulta 1,7–2,3 s (no indexables).
- Schema `Organization` único con `@id`, referenciado por `WebSite`,
  `Service` y `BreadcrumbList`. JSON-LD válido en todas las páginas.

### 3.2 Problemas, por gravedad

**Altos**

1. **Host duplicado de Elastic Beanstalk.** Sirve todo el sitio con 200 y
   canonical a sí mismo (el canonical se arma con `request.get_host()`). Si
   Google lo descubre, compite con `www.amudtech.com`. Lo mismo afecta a
   `og:url`, al `@id` del schema y a la línea `Sitemap:` de robots.txt.
2. **Dominio sin `www` roto en rutas internas** (§1.3): solo la raíz redirige.
3. **La marca no aparece en los resultados.** Las búsquedas «"Amud
   Technologies"» y «amudtech.com depósitos judiciales» no devuelven el
   sitio (2026-12-23). Indica indexación nula o mínima. No hay meta de
   verificación de Google en el HTML; no se sabe si Search Console está
   configurado (verificación por DNS posible).
4. **Política de Tratamiento de Datos publicada con marcadores sin
   completar**: «[Día, mes y año]» aparece 8 veces, y la meta description
   empieza con «Fecha de entrada en vigencia: [Día, mes y año]…». Es un
   problema legal antes que SEO (pendiente desde 2026-12-10).

**Medios**

5. **«Inteligencia patrimonial» en el title y la description de la home** y
   en `knowsAbout` del schema `Organization` (excluido por el brief).
6. **Home con muy poco texto indexable**: H1, subtítulo, etiquetas del
   formulario. Por diseño (D45) y correcto para el usuario, pero el title, la
   description y el schema tienen que cargar todo el significado de la
   página.
7. **Description por defecto del sitio** (en `base.html`) y la del schema
   dicen «identifica dinero, activos y derechos económicos»: no coinciden con
   el texto visible actual de Nosotros ni de la home.
8. **Meta descriptions de los documentos legales generadas del cuerpo**
   («El sitio web www.amudtech.com (en adelante, «el Sitio»)…»).
9. **Jerarquía de encabezados:**
   - Términos y Condiciones: 8 `<h2>` vacíos (`<h2><br></h2>` del editor).
   - Política de datos: capítulos en `<h3>` sin ningún `<h2>`.
   - Landing: el H1 es «Depósitos judiciales Susceptibles de prescripción»
     (dos textos en un `<span>`, sin separador al leerse plano).
   - El pie añade un `<h2>` («No deje que sus derechos económicos…») a todas
     las páginas: un encabezado de sección ajeno al contenido de cada una.
   - Nosotros: H2 «Radares» bajo la etiqueta «Nuestras soluciones»; el
     encabezado indexable es el menos descriptivo de los dos.
10. **Breadcrumb de la landing** apunta «Soluciones» a
    `/nosotros/#soluciones`: Google descarta el fragmento, así que el nivel
    intermedio es en realidad «Nosotros».
11. **Imagen social**: `og:image` es el icono de 180 px y `twitter:card`
    `summary`. Al compartir, aparece un icono pequeño, no una tarjeta.
12. **Schema `Organization` incompleto**: sin `legalName` (los Términos dicen
    «Amud Technologies S.A…»), sin `sameAs` (no hay perfiles externos
    enlazados), sin `contactPoint`.

**Bajos**

13. Sin `Strict-Transport-Security`.
14. Sitemap sin `lastmod` en las páginas estáticas.
15. `/guias/` responde 200 con `noindex` y sin contenido (correcto mientras
    no haya artículos; no está enlazada).
16. Core Web Vitals: sin datos de campo (el sitio no tiene tráfico suficiente
    para CrUX); no se ejecutó Lighthouse. Por el peso (HTML 10–45 KB, CSS
    37–44 KB sin comprimir, sin imágenes, JS diferido) no se espera un
    problema, pero no está medido.

---

## 4. Diagnóstico semántico

### 4.1 Lo que Google puede entender hoy

- **De la landing**: entiende bien el tema (depósitos judiciales,
  prescripción, Ley 1743, consulta por NIT o cédula, Colombia). Es la única
  página con contenido sustancial y la mejor candidata a posicionar.
- **De la empresa**: muy poco. La home no tiene texto; Nosotros describe la
  empresa en términos abstractos («derechos económicos», «capas»,
  «radares») sin anclarlos a algo buscable salvo el único radar. Ningún texto
  dice qué tipo de empresa es en palabras que alguien buscaría (por ejemplo,
  que trabaja con información judicial pública).
- **Del buscador general**: nada en el HTML de la home dice qué consulta,
  en qué información, ni qué devuelve; solo «Identifique recursos que
  podrían pertenecerle».
- **Del monitoreo de procesos judiciales**: nada. La frase más cercana está
  en Nosotros («Vigilar procesos y actuaciones caso por caso…»), presentada
  como problema, no como algo que Amud hace.
- **De análisis de datos**: la capa «Análisis» lo describe; las cifras y
  gráficos de la landing lo demuestran, pero nada lo conecta.

### 4.2 Inconsistencias de lenguaje

| Concepto | Variantes en el sitio | Dónde |
|---|---|---|
| Lo que Amud identifica | «recursos» · «derechos económicos» · «dinero, activos y derechos económicos» · «activos, acreencias y derechos económicos» · «recursos económicos» · «dinero» | Home, Nosotros, pie, schema, metas |
| Lo que Amud es | «Inteligencia sobre derechos económicos» (H1) · «inteligencia patrimonial» (title home) · «empresa privada e independiente de tecnología» (schema) · «monitorea, identifica, analiza y gestiona» (meta Nosotros) | — |
| Los productos | «Soluciones» (nav, etiqueta) · «Radares» (H2) · «radar» · «Radar de depósitos judiciales» (schema, no visible) · «Depósitos judiciales» (visible) | Nav, Nosotros, schema |
| La herramienta | «Consultar» (nav, botón) · «consulta gratuita» · nunca «buscador» | Home, landing |
| La unidad temporal | «periodo» (2026-2) · «publicación» (detalle) | Landing, detalle |
| Depósitos | «depósito judicial» · «título judicial» (solo una vez, en una respuesta) | Landing |
| Estado del depósito | «sin reclamar» (title) · «susceptibles de prescripción» (H1) | Landing |
| La página de inicio | «Consultar» (nav) · «Inicio» (breadcrumb) | Nav, breadcrumb |

La más costosa para SEO: la home y la empresa no tienen un término estable.
Google ve cinco formas distintas de decir qué hace Amud y ninguna repetida
entre title, H1, description y schema.

### 4.3 Inconsistencia menor de datos

En «Por rango de valor» el total de depósitos es 2.882.413; en el resto de la
landing, 2.882.420 (7 depósitos sin valor quedan fuera de los rangos). No es
SEO, pero es una cifra visible que no cuadra.

---

## 5. Indexación y posicionamiento

### 5.1 Problemas de indexación

- Host de Elastic Beanstalk indexable (§3.2-1) y dominio sin `www` roto
  (§3.2-2).
- Sin evidencia de que Google tenga el sitio indexado (§3.2-3).
- Documento legal con marcadores en el sitemap (§3.2-4).
- Lo demás está bien resuelto: las páginas por consulta no pueden indexarse
  y no exponen datos (§1.2).

### 5.2 Lo que muestran los resultados de búsqueda (2026-12-23)

- **Consulta de depósitos judiciales por cédula o NIT**: resultados casi solo
  de PDF de la Rama Judicial (autos de juzgados, manuales). Según avisos
  judiciales, la vía oficial es el portal del Banco Agrario, con registro
  previo y una tarifa por consulta (un aviso cita $5.000 + IVA; dato sin
  verificar). La Rama Judicial publica el inventario en Excel por seccional.
  No hay competidores privados visibles. **Es la oportunidad más clara**, y
  «consulta gratuita y sin registro» es una diferencia real.
- **Prescripción de depósitos judiciales**: Corte Suprema (STC15773-2026:
  la prescripción no es automática), Rama Judicial, notarías. Contenido
  informativo; base para artículos, no para la landing.
- **«Títulos judiciales»**: es el término de uso común (despachos, Banco
  Agrario); el sitio lo usa una sola vez.
- **Consulta y seguimiento de procesos judiciales**: dominado por la
  Consulta de Procesos Nacional Unificada de la Rama Judicial, prensa
  («cómo saber si tengo un proceso con mi cédula») y herramientas privadas
  de vigilancia judicial (Lupa Jurídica, Tyba, Monolegal). Según un
  comunicado de 2024, la Rama Judicial no permite consultas automatizadas ni
  robots sobre su aplicativo (vigencia en 2026 sin confirmar). **Amud no
  tiene hoy ninguna página que compita ahí**, y cualquier texto debe
  presentarlo como servicio prestado por personas, nunca como monitoreo
  automático.
- **«Cómo saber si tengo dinero a mi nombre»**: prensa y trámites oficiales.
  Intención amplia (cuentas, pensiones, subsidios) que Amud solo cubre en
  parte.
- **«Inteligencia patrimonial»**: excluido por el brief.
- **«Amud Technologies»**: el sitio no aparece.

### 5.3 Oportunidades, por área (hipótesis sin volumen)

| Área | Intención | Búsquedas candidatas | Página |
|---|---|---|---|
| C. Depósitos | Consulta (transaccional) | consulta depósitos judiciales por cédula / por NIT; consultar títulos judiciales; depósitos judiciales sin reclamar | `/depositos-judiciales/` |
| C. Depósitos | Identificación / recuperación | depósitos judiciales susceptibles de prescripción; listado depósitos judiciales prescripción 2026; cómo reclamar un depósito judicial | Landing; artículos |
| C. Depósitos | Informativa | qué es un depósito judicial; prescripción depósitos judiciales; Ley 1743 de 2014 | Artículos (no existen) |
| B. Buscador | Identificación de recursos | consultar si tengo dinero a mi nombre; consulta por NIT o cédula de dinero sin reclamar | `/` (limitado por el poco texto) |
| A. Empresa | Navegacional | Amud Technologies; AmudTech; Amud | `/`, `/nosotros/` |
| D. Monitoreo | Monitoreo | seguimiento de procesos judiciales; vigilancia de procesos judiciales para empresas; monitoreo de actuaciones judiciales | **Ninguna página hoy** |
| E. Análisis | Análisis | análisis de datos judiciales; cifras de depósitos judiciales en Colombia | Landing (cifras); Nosotros |

Descartadas (intención distinta o incompatible con la autoconsulta, D24):
«investigación de bienes», «rastreo patrimonial», «identificación de
activos» de terceros.

### 5.4 Qué página debería posicionar qué

- `/depositos-judiciales/` → todo el grupo C. Es la página fuerte.
- `/` → marca + buscador general (B). Por su poco texto, competirá poco en
  búsquedas genéricas.
- `/nosotros/` → empresa (A) y el ámbito E; hoy es la única candidata para D
  si no se crea una página propia.
- Legales → indexables, sin objetivo de posicionamiento.
- Páginas por consulta → nunca.

### 5.5 Arquitectura y enlaces internos

- Home → landing: solo por el desplegable «Soluciones» del nav.
- Nosotros → landing: «Ver el radar →» (texto genérico) y el nav.
- Landing → home: breadcrumb «Inicio» y nav «Consultar».
- Landing → Nosotros: solo el nav.
- Ninguna página enlaza a Nosotros con un texto que diga qué es la empresa.
- Los únicos textos de enlace descriptivos hacia la landing son «Depósitos
  judiciales» (nav). Funciona, pero no hay variedad.

### 5.6 Sobre `docs/seo-strategy.md` (2026-12-10)

- Usa «inteligencia patrimonial» como término de marca y categoría (home,
  schema, plan editorial grupo B): **contradice el brief**; debe retirarse.
- Su política de indexación de páginas por consulta (§8) es correcta y está
  implementada: se mantiene.
- Pendientes que siguen abiertos: política de datos con marcadores, `:443` en
  la redirección, imagen Open Graph, `sameAs`, Search Console.
- Su plan editorial (artículos A1–A10) no se ejecutó: `/guias/` está vacío.

---

## 6. Limitaciones del análisis

- Sin Search Console: no se sabe qué está indexado, con qué búsquedas
  aparece el sitio, ni si hay errores de rastreo.
- Sin Keyword Planner u otra fuente de volumen: todas las palabras clave son
  hipótesis.
- Sin Core Web Vitals de campo ni Lighthouse.
- Resultados de búsqueda vistos desde una herramienta con sede en EE. UU.,
  no desde Colombia: el orden real puede variar.
- La tarifa del Banco Agrario y la restricción de la Rama Judicial a
  consultas automatizadas no están verificadas en las fuentes oficiales
  vigentes.

---

## 7. Decisiones que necesita la Etapa 2

1. **Monitoreo de procesos judiciales (área D).** Hoy no tiene página. Opciones:
   - (a) Nombrarlo en el contenido existente (capa «Monitoreo» de Nosotros),
     sin página nueva. Coherente con el diseño; posicionamiento débil.
   - (b) Una página propia que describa el servicio tal como se presta hoy.
     Es una superficie comercial nueva, que el proyecto exige registrar como
     decisión (CLAUDE.md).
2. **Término principal para la empresa** (sustituto de «inteligencia
   patrimonial»), elegido entre las expresiones ya visibles: «derechos
   económicos» (H1 de Nosotros, pie) o «recursos» (home).
3. **Correcciones de infraestructura** fuera del código: dominio sin `www`
   (registrador/DNS), host de Elastic Beanstalk, Search Console.
4. **Política de datos**: completar las fechas o retirarla del sitio hasta
   tenerla lista.
