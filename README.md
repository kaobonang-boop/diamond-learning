# Diamond Learning

Exam-preparation platform for Botswana students (PSLE, JCE, BGCSE): level-restricted library of papers, mark schemes and notes with a built-in PDF viewer, monthly subscriptions capped at the exam period, and a staff area.

Stack: Django 6.1, PostgreSQL, WhiteNoise, gunicorn, self-hosted PDF.js. No third-party scripts, fonts or CDNs.

## Run it locally
```bash
python3.13 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
createdb diamond_learning            # or set DATABASE_URL
cp .env.example .env                 # defaults are fine for development
python manage.py migrate && python manage.py createcachetable
python manage.py seed_demo           # optional: clearly-labelled DEMO data
python manage.py createsuperuser     # staff account for /manage/
python manage.py runserver
```
Demo students (after `seed_demo`): `demo.jce@example.com`, `demo.bgcse@example.com`, password `demo-password-123`. **Never run `seed_demo` in production.**

## Tests
```bash
python manage.py test tests
```
Runs against a real PostgreSQL test database (created and dropped automatically).

## Where things live
| Path | What |
|---|---|
| `apps/accounts` | email login, registration, profile, **`access.py` (the one access rule)** |
| `apps/academics` | levels, subjects, years, papers, examination periods, upgrade rules |
| `apps/resources` | documents, private storage, library, PDF viewer views |
| `apps/subscriptions` | plans, subscriptions, **`services.py` (all business rules)** |
| `apps/payments` | providers (sandbox, DPO Pay), checkout, return verification, signed webhook |
| `apps/dashboard` | student dashboard, staff `/manage/`, activity and audit log |
| `docs/` | deployment, payments, animations, architecture notes |

See `docs/DEPLOYMENT.md` before going live and `docs/PAYMENTS.md` before taking real money.
