# Zipcode API (Códigos Postales MX)

Django service that serves Mexican postal-code data from the SEPOMEX catalog.
Given a postal code it returns `{ codigoPostal, municipio, estado, colonias[] }`.
Consumed by the events API as the provider behind `/api/v1/zip-code`.

> Part of the **murket-infrastructure** stack. To run the full platform, clone and
> start it from there first — see [`../murket-infrastructure/README.md`](../murket-infrastructure/README.md).

## Stack

- Python 3.12 · Django 5.2 LTS · Gunicorn
- PostgreSQL 15
- Docker (multi-stage build)

## Layout

```
codigosPostalesMx/        # Django project shell (settings package, urls, wsgi)
  settings/{base,prod,test}.py
django_postalcodes_mexico/  # reusable app: models, views, the SEPOMEX importer
tests/                    # service test suite (sqlite, settings.test)
requirements/{base,dev}.txt
Dockerfile                # multi-stage: base / builder / production / test
Dockerfile.dev            # dev image: bind-mount + autoreload
start.sh / start.dev.sh   # entrypoints (migrate + seed + serve)
```

## Local development

The service runs as part of the `murket-infrastructure` stack:

```bash
cd ../murket-infrastructure
docker compose up -d zipcode-api
```

Direct request (port 8009):

```bash
curl -sL http://localhost:8009/03103/ | python3 -m json.tool
```

## Tests

```bash
docker build --target test -t zipcode-test . && docker run --rm zipcode-test
```

CI runs the same test target on every pull request.

## Seeding

`importpostalcodesmx` downloads the SEPOMEX catalog from Correos de México and
seeds the database once (idempotent). Force a refresh with:

```bash
python manage.py importpostalcodesmx --force
```

If the download fails, the command stops with
`CommandError: Could not get the postal code catalog from Correos de México: ...`
and the service does not start. Load the catalog by hand:

1. Download it in XML from the [Correos de México page](https://www.correosdemexico.gob.mx/SSLServicios/ConsultaCP/CodigoPostal_Exportar.aspx) and unzip it.
2. Put `CPdescarga.xml` in this repo's root. Git ignores it.
3. Load it and start the service:

```bash
cd ../murket-infrastructure
docker compose run --rm --entrypoint python zipcode-api manage.py importpostalcodesmx --file CPdescarga.xml
docker compose up -d zipcode-api
```

If a catalog is already loaded, add `--force` to replace it.

## Health check

`GET /health/` answers `200 {"status": "ok"}` when the database answers and the
catalog is loaded, and `503 {"status": "unavailable"}` otherwise. The stack's
healthcheck calls it, so the events API starts only once lookups work. The
healthcheck sends `Host: zipcode-api`, the name the events API uses, so
`ALLOWED_HOSTS` must keep `zipcode-api`.

## Environment

See `.env.example`. Required: `SECRET_KEY`, `ALLOWED_HOSTS`, `POSTGRES_DB`,
`POSTGRES_USER`, `POSTGRES_PASSWORD` (and optionally `POSTGRES_HOST`, `POSTGRES_PORT`).

`ALLOWED_HOSTS` lists the host names the service answers to, separated by
commas, for example `zipcode-api,localhost,127.0.0.1`. Any other host gets a
400, including a tunnel's public name. There is no default. If it is missing,
empty or `*`, the service refuses to start. In the murket-infrastructure stack
it comes from `ZIPCODE_ALLOWED_HOSTS`. A deployment outside the stack must list
the names its clients and health checks use. Each refused host leaves one line
in the service log: `ERROR django.security.DisallowedHost Invalid HTTP_HOST header: '...'`.

This is not access control. A client that reaches the port can still send
`Host: localhost`. What keeps the service private is that the stack binds it to
`127.0.0.1` and no tunnel publishes it.

## Upstream

Forked from [`EduardoZepeda/django-postalcodes-mexico`](https://github.com/EduardoZepeda/django-postalcodes-mexico).
The `django_postalcodes_mexico/` app is kept as a mirror of the upstream package
so fixes can be cherry-picked; the surrounding service scaffolding is ours.
