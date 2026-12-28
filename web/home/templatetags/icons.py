"""Inline SVG icons: Lucide 0.469.0 (ISC licence), only the ones in use.

`{% icon "check" %}` draws one, sized and coloured by the text around it;
decorative always, so the label next to it carries the meaning."""

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

_PATHS = {
    "arrow-down": ('<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>'),
    "arrow-left": ('<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>'),
    "arrow-right": ('<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>'),
    "briefcase": (
        '<path d="M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><rect width="20" height='
        '"14" x="2" y="6" rx="2"/>'
    ),
    "calendar-clock": (
        '<path d="M21 7.5V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h3.5"/><path '
        'd="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h5"/><path d="M17.5 17.5 16 16.3V'
        '14"/><circle cx="16" cy="16" r="6"/>'
    ),
    "chart-no-axes-column": (
        '<line x1="18" x2="18" y1="20" y2="10"/><line x1="12" x2="12" y1="20" y2="4"/><'
        'line x1="6" x2="6" y1="20" y2="14"/>'
    ),
    "check": ('<path d="M20 6 9 17l-5-5"/>'),
    "chevron-down": ('<path d="m6 9 6 6 6-6"/>'),
    "circle-alert": (
        '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1'
        '="12" x2="12.01" y1="16" y2="16"/>'
    ),
    "file-text": (
        '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d='
        '"M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16'
        ' 17H8"/>'
    ),
    "list-checks": (
        '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M'
        '13 12h8"/><path d="M13 18h8"/>'
    ),
    "mail": (
        '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 '
        '1.94 0 0 1-2.06 0L2 7"/>'
    ),
    "menu": (
        '<line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/><lin'
        'e x1="4" x2="20" y1="18" y2="18"/>'
    ),
    "message-circle": ('<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>'),
    "radar": (
        '<path d="M19.07 4.93A10 10 0 0 0 6.99 3.34"/><path d="M4 6h.01"/><path d="M2.2'
        '9 9.62A10 10 0 1 0 21.31 8.35"/><path d="M16.24 7.76A6 6 0 1 0 8.23 16.67"/><p'
        'ath d="M12 18h.01"/><path d="M17.99 11.66A6 6 0 0 1 15.77 16.67"/><circle cx="'
        '12" cy="12" r="2"/><path d="m13.41 10.59 5.66-5.66"/>'
    ),
    "scale": (
        '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8'
        ' 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18'
        '"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>'
    ),
    "search": ('<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>'),
    "shield-check": (
        '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1'
        " 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5"
        'a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>'
    ),
    "x": ('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>'),
}


@register.simple_tag
def icon(name: str, css_class: str = "") -> str:
    return format_html(
        '<svg class="{}" viewBox="0 0 24 24" aria-hidden="true">{}</svg>',
        f"ico {css_class}".strip(),
        mark_safe(_PATHS[name]),
    )
