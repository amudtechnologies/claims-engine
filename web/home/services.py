"""Amud's services, worded once (D31, D32).

Two pages show them: the radar detail page's services section
(`home/_services.html`) and the judicial-deposits landing's «Con Amud»
column. Both read this module (`{% amud_services as services %}`), so the
two can never drift apart. One line per item, on both pages.

Worded for anyone — person, company or institution: never "entidad",
"organización" or "empresas". Item 04 is a periodic monitoring — never
"automatic", "real-time" or "alerts": no such system exists. Item 02's
free consultation is the published information, structured — never a
separate analysis (D31 dropped that promise).
"""

TITLE = "Identificamos dinero. Facilitamos su recuperación."

LEAD = (
    "Identificamos recursos económicos asociados a procesos judiciales, "
    "localizamos dónde se encuentran y gestionamos su recuperación."
)

ITEMS = (
    (
        "Identificación de depósitos judiciales",
        "Ubicamos los depósitos asociados a un NIT o cédula y consolidamos sus valores.",
    ),
    (
        "Información estructurada y consulta gratuita",
        "Organizamos las publicaciones judiciales por identificación, juzgado y periodo. "
        "La consulta es gratuita.",
    ),
    (
        "Gestión de recuperación de recursos",
        "Verificamos la titularidad y gestionamos la reclamación.",
    ),
    (
        "Seguimiento de procesos judiciales",
        "Monitoreamos periódicamente procesos y actuaciones judiciales.",
    ),
)
