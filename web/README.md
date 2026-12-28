# web

The public-facing Django site — `home` (company page, document-number search
hero, `/radares/` and the consolidated `/resultados/`), `cms` (pages and
articles) and one app per radar (`judicial_deposits` today). Each radar app
owns its landing, detail, search and templates and registers a `RadarSpec`
(`home/radars.py`) from `AppConfig.ready()`; see `CLAUDE.md` at the repo root.

## Local development

```bash
uv sync
cd web
uv run python manage.py migrate
uv run python manage.py sync_core_cache   # needs AWS creds; populates the document-number search cache
uv run python manage.py runserver
```

With no env vars set, this runs exactly like before: `DEBUG=True`, sqlite at
`web/db.sqlite3`, the built-in insecure `SECRET_KEY`, no `ALLOWED_HOSTS`
restriction.

## Environment variables

| Variable | Used for | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | Django's `SECRET_KEY` | dev placeholder with `DJANGO_DEBUG=True`; without it the app **refuses to start** |
| `DJANGO_DEBUG` | `DEBUG` (`'True'`/`'False'`) | `False`; `manage.py` sets `True` when it isn't set |
| `DJANGO_ALLOWED_HOSTS` | `ALLOWED_HOSTS`, comma-separated | empty |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `CSRF_TRUSTED_ORIGINS`, comma-separated, scheme included (e.g. `https://amud.co`) | empty |
| `DJANGO_CANONICAL_HOST` | The one public host (production: `www.amudtech.com`); any other named host is 301'd to it, path kept (`docs/seo-strategy.md`) | empty (no redirect) |
| `DJANGO_HSTS_SECONDS` | `SECURE_HSTS_SECONDS` when `DJANGO_DEBUG` is off | `2592000` (30 days) |
| `DB_HOST` | Switches `DATABASES` to Postgres when set; sqlite otherwise | unset (sqlite) |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Postgres connection, required when `DB_HOST` is set | — |
| `DB_PORT` | Postgres port | `5432` |
| `CLAIMS_ENGINE_BUCKET` | S3 bucket `sync_core_cache` reads from | `amud-technologies` |
| `CORE_CACHE_SYNC_INTERVAL_SECONDS` | Background re-sync interval in the container entrypoint | `86400` (daily) |
| `GUNICORN_WORKERS` | Gunicorn worker count | `2` |
| `SEARCH_RATE_LIMIT_PER_MINUTE` | Distinct numbers one client may search in 60 s (0 = no per-minute limit) | `15` |
| `SEARCH_RATE_LIMIT_PER_DAY` | Distinct numbers one client may search in 24 h (0 = no daily limit) | `50` |
| `SEARCH_RATE_LIMIT_TRUSTED_PROXIES` | Proxies appending to `X-Forwarded-For` before gunicorn (EB: ALB + nginx) | `2` (`0` with `DJANGO_DEBUG`) |
| `PORT` | Port gunicorn binds | `8000` |

AWS credentials for `sync_core_cache`'s `boto3` calls come from the
container's IAM role in production (App Runner instance role / ECS task
role) — never static access keys there. Static keys stay confined to the
pipeline's GitHub Actions secrets (D25); the web app is a different trust
boundary.

## Container

Built from the **repo root**, not `web/` — the app imports `src/claims_engine`
(`judicial_deposits/core_cache.py`), so both trees have to be in the build
context:

```bash
docker build -t claims-engine-web -f Dockerfile .
docker run --rm -p 8000:8000 \
  -e DJANGO_DEBUG=False \
  -e DJANGO_SECRET_KEY=... \
  -e DJANGO_ALLOWED_HOSTS=localhost \
  -e AWS_ACCESS_KEY_ID=... -e AWS_SECRET_ACCESS_KEY=...  # local run only; use an IAM role in AWS \
  claims-engine-web
```

The entrypoint (`web/entrypoint.sh`) runs migrations, does a blocking first
`sync_core_cache` so the app never serves "not synced" on a cold start, then
re-syncs in the background on `CORE_CACHE_SYNC_INTERVAL_SECONDS` alongside
gunicorn — `core_cache.py` is explicit that this has to stay off the
request path.

The background re-sync is incremental: it downloads only the objects whose
S3 ETag changed since the last sync, so an unchanged sync is a few HEAD
requests (~2 s, nothing downloaded). The landing's corpus statistics
(`corpus_stats.json`) are computed only by the startup sync
(`sync_core_cache --corpus-stats`), before gunicorn starts: the aggregation
peaks at ~440 MB and ran the 1 GB production instance out of memory when the
background sync did it next to the web workers. After a new publication is
loaded, the statistics refresh on the next deploy or restart.

## Deploying to AWS

Recommended target: **App Runner**, built from this `Dockerfile`. It builds
straight from the image, handles TLS/scaling/health checks, and needs no
servers to patch — a better fit for this project's stated bias against
heavier infra (`CLAUDE.md`'s excluded-stack list) than standing up ECS or a
raw EC2 box.

1. **RDS Postgres** (small instance, e.g. `db.t4g.micro`) for Django's own
   auth/session/admin tables — this is the "system's own transactional
   tables" half of the serving layer per `CLAUDE.md`, unrelated to the
   `marts` layer, which doesn't exist yet (Phase 6 is deferred). Set
   `DB_HOST`/`DB_NAME`/`DB_USER`/`DB_PASSWORD`.
2. **IAM role** for the App Runner instance with read access to
   `s3://amud-technologies/core/*` (and `raw/`/`staging/`/`marts/` only if
   the app ever needs them — it doesn't today) — this is what
   `sync_core_cache` authenticates with, no access keys in the environment.
3. **App Runner service** from this Dockerfile (source: ECR, or GitHub with
   auto-build). Set the env vars above; `PORT` doesn't need to be set — App
   Runner defaults to 8000, matching the entrypoint's default.
4. **Custom domain + `DJANGO_ALLOWED_HOSTS`/`DJANGO_CSRF_TRUSTED_ORIGINS`**
   once the domain is attached.

`sync_core_cache` runs per-instance, not shared — if App Runner scales to
multiple instances each keeps its own cache in sync independently. That's
redundant S3 traffic, not a correctness problem, and matches this project's
preference for no shared-state orchestration.

## Admin access

Five failed logins from one client lock it out for an hour (`django-axes`,
settings `AXES_*`). To lift a lockout: `python manage.py axes_reset`, or
delete the attempts in the admin («Axes»). Both Summernote routes require a
staff user.

## CMS (artículos)

Editorial content lives in the `cms` app and is managed from Django Admin
(`/management/admin/`) — no code change or redeploy to add, edit, publish or
remove content. The CMS has no pages (D42): «Nosotros» (`home/about.html`) and
the legal texts (`home.LegalDocument`) belong to `home`.

- **Artículos** (`/guias/<slug>/`, listing `/guias/`, categories
  `/guias/categoria/<slug>/`) with author, categories and SEO fields (cards show the start of the body).
- Visibility: only `status = Publicado` with `published_at <= now` is public
  and in `/sitemap.xml`; «Recursos» (nav and footer) shows only while one is. Drafts 404 publicly; staff with change
  permission can preview them (marked `noindex`). A future `published_at`
  schedules publication.
- Changing the slug of published content creates a 301 `Redirect` automatically.
- Permissions: `cms.publish_article` is required to change status or
  publication date; editors without it save drafts.
- Body HTML is sanitized on save (`cms/sanitize.py`, `nh3`); the editor
  (django-summernote, MIT) is attached only in `cms/admin.py`.
- Media: production sets `MEDIA_S3_BUCKET` (`amud-technologies-media`, private, all
  public access blocked). Uploads go to `media/` in that bucket and are served
  back through Django at `/media/<path>` (images only); the instance role has
  `media-bucket-rw` (Put/Get/DeleteObject on `media/*`). Without the variable,
  uploads go to `web/var/media` (lost on redeploy).

Deploying: `uv sync`, `migrate` (the entrypoint already runs it), `collectstatic`.
Migrations are additive (new tables only).
