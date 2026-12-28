"""Indexing policy for the per-query pages (docs/seo-strategy.md, «Páginas por
consulta»), and the redirect of every other host to the canonical one.

/resultados/ and each radar's own per-query page carry a document number in
the query string and show what is on record for it. They must never appear
in a search engine, but they must stay *crawlable*: a page blocked in
robots.txt is never fetched, so its `noindex` is never read, and a blocked
URL that someone links to can still be indexed bare — document number in
the URL included. So robots.txt leaves them open and every response on
those paths (results, redirects, errors alike) carries
`X-Robots-Tag: noindex, nofollow, noarchive`, on top of the templates'
meta robots tag. The paths come from the radar registry, so a new radar's
per-query page is covered by registering it.
"""

import ipaddress

from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.http import HttpResponsePermanentRedirect
from django.http.request import split_domain_port
from django.urls import reverse
from django.utils.csp import build_policy

from . import radars

NOINDEX = "noindex, nofollow, noarchive"


def private_paths() -> list[str]:
    return [reverse("home:results")] + [
        reverse(name) for spec in radars.all_radars() for name in spec.private_url_names
    ]


class PrivatePagesNoIndexMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path in private_paths():
            response["X-Robots-Tag"] = NOINDEX
            # What is on record for a number must not stay in a shared
            # computer's cache, nor in a CDN's.
            response["Cache-Control"] = "private, no-store"
        return response


class SecurityHeadersMiddleware:
    """Permissions-Policy on every response, and the admin's own Content
    Security Policy (settings.ADMIN_CSP). Django's CSP middleware, outside
    this one, adds settings.SECURE_CSP to whatever has none yet."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.admin_csp = build_policy(settings.ADMIN_CSP)

    def __call__(self, request):
        response = self.get_response(request)
        response["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(), payment=()"
        if request.path.startswith("/management/"):
            response["Content-Security-Policy"] = self.admin_csp
        return response


class CanonicalHostMiddleware:
    """301 every named host other than settings.CANONICAL_HOST to it, same
    path and query (docs/seo-strategy.md, «Host canónico»). Without it the
    Elastic Beanstalk CNAME served the whole site with a canonical naming
    itself — a full duplicate of the public site. IP hosts are left alone:
    they are the load balancer's health checks, not visitors."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        canonical = settings.CANONICAL_HOST
        if canonical:
            try:
                hostname = split_domain_port(request.get_host())[0].strip("[]")
            except DisallowedHost:
                hostname = ""  # Django answers 400 further down, as before.
            if hostname and hostname != canonical and not _is_ip(hostname):
                return HttpResponsePermanentRedirect(
                    f"https://{canonical}{request.get_full_path()}"
                )
        return self.get_response(request)


def _is_ip(hostname: str) -> bool:
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        return False
    return True
