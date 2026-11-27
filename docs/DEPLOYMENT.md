# Deployment (Render)

`render.yaml` describes a web service, a PostgreSQL database and a daily cron for `expire_subscriptions`. **Applying it creates billable resources and a new service**; it does not touch the existing live site until you point your domain at it.

## Before first deploy
1. **Document storage.** Render's disk is wiped on redeploy. Create a private S3-compatible bucket (Cloudflare R2, Backblaze B2 or AWS S3) and set the five `DOCUMENT_BUCKET_*` variables. Without them uploads are lost on every deploy (the app warns at start-up).
2. **Email** (password reset and expiry notices): an SMTP account; set `EMAIL_*`, `DEFAULT_FROM_EMAIL`.
3. `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, a non-default `DJANGO_ADMIN_URL`.
4. Payments: see `PAYMENTS.md`. Leave the sandbox off.
5. Do **not** run `seed_demo`. Create real levels' subjects, years, examination periods and plans in `/manage/`; without an examination period a plan cannot be sold.
6. `python manage.py createsuperuser` (Render shell).

## Hero photo
Put a licensed photograph at `static/img/hero.jpg` (about 1400×1000) and redeploy. Until then the designed diamond graphic is shown.

## Backups
Enable Render's daily Postgres backups (paid plans) and, separately, `pg_dump` weekly to the document bucket's sibling bucket. Enable bucket versioning. Test a restore once.

## Operations
- Health check: `/healthz/` (checks the database).
- Errors: set `SENTRY_DSN` (PII sending is off).
- Logs go to stdout.
- Static files: WhiteNoise with hashed names; `collectstatic` runs in the build.
