# ConvosisBooks

A financial operating system and accounting web application built with Django, featuring glassmorphism design aesthetics and ConvoBooks-style item management.

## Stack migration foundation

The backend targets Python 3.12 and Django 5.2 LTS. The existing Django-served
JavaScript application and its API routes remain active while the React 19 and
DRF migrations proceed incrementally. A minimal React entry point is built to
`/static/books/react/`; existing screens are not replaced by this foundation.

The container stack uses PostgreSQL 17, Redis, Celery, Gunicorn, and Nginx:

1. Copy `.env.example` to `.env` and replace its local-only values.
2. Run `docker compose up --build`.
3. Open `http://localhost/`. The React foundation is available at
   `/static/books/react/index.html`.

The existing Render deployment remains unchanged. The Docker Compose stack is
the initial deployment path for the requested Nginx/PostgreSQL/Redis services.

## ECS deployment migrations

The CodeBuild project using `buildspec.yml` runs a one-off database migration
task after pushing the image and before producing the ECS deployment artifacts.
The web service is not updated if migrations fail. Configure these CodeBuild
environment variables:

- `ECS_WEB_SERVICE`: ECS web service name in the cluster.
- `ECS_CLUSTER`: ECS cluster name (defaults to `cnvs-cluster`).
- `ECS_WEB_CONTAINER`: web container name (defaults to `web`).
- `ECS_MIGRATION_TIMEOUT_SECONDS`: task timeout (defaults to 1800).

The migration task is registered from the web service's current task definition,
with only its web image replaced by the image built for this deployment. It
inherits the service's environment, secrets, task roles, and networking. Its
command is `python manage.py migrate_locked --noinput`; this runs Django's
standard migrations while holding a PostgreSQL advisory lock so concurrent
deployment builds cannot run migrations at the same time.

The CodeBuild role needs permission to describe the ECS service and task
definition, register task definitions, run/describe/stop tasks, and pass the
task and execution roles used by the web service. It also needs the existing
ECR permissions. The build environment must provide AWS CLI and `jq`.

# Convobooks


