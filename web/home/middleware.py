"""Indexing policy for the per-query pages (docs/seo-strategy.md §8).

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

from django.urls import reverse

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
        return response
