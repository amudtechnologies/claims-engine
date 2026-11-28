"""Amud's services, worded once (D31, D32).

Two pages show them: the radar detail page's services section
(`home/_services.html`) and the judicial-deposits landing's «Con Amud»
column. Both read this module (`{% amud_services as services %}`), so the
two can never drift apart.

Worded for anyone — person, company or institution: never "entidad",
"organización" or "empresas". Item 04 is a periodic monitoring — never
"automatic", "real-time" or "alerts": no such system exists. Item 02's
«informe de inteligencia» is the free consultation itself — the published
information, structured — never a separate analysis (D31 dropped that
promise).
"""

TITLE = "Identificamos dinero. Facilitamos su recuperación."

LEAD = (
    "Identificamos recursos económicos asociados a procesos judiciales, "
    "localizamos dónde se encuentran y gestionamos su recuperación."
)

ITEMS = (
    (
        "Identificación de depósitos judiciales",
        "Identificamos depósitos judiciales asociados a un número de identificación, "
        "consolidamos sus valores y analizamos su distribución, evolución y estado de "
        "publicación.",
    ),
    (
        "Información estructurada y consulta gratuita",
        "Transformamos publicaciones y registros judiciales dispersos en información "
        "normalizada, histórica y organizada por identificación, depósito, juzgado y "
        "periodo. La consulta por NIT o cédula es gratuita y entrega ese informe de "
        "inteligencia, fácil de leer y entender.",
    ),
    (
        "Gestión de recuperación de recursos",
        "Apoyamos la localización, la verificación de titularidad y la gestión de "
        "recursos económicos pendientes de recuperación, desde la identificación del "
        "derecho hasta su reclamación.",
    ),
    (
        "Seguimiento de procesos judiciales",
        "Monitoreamos periódicamente procesos y actuaciones judiciales para detectar "
        "eventos relevantes, posibles recuperaciones y cambios que requieren atención.",
    ),
)
