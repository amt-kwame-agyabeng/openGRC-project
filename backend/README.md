# openGRC backend

Run from `backend/` (Python 3.12):

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt      # requirements-ai.txt for AI features
    cp .env.example .env                 # or use the existing root .env
    python manage.py migrate
    python manage.py create_organization "Kestrel Supply Co." kestrel admin@kestrel.test
    python manage.py runserver

Sign in at http://localhost:8000/login/. Checks: `./scripts/check.sh`

In Docker set `POSTGRES_HOST=db` and `POSTGRES_PORT=5432`, and run `migrate` before the app starts.
The first migration creates the `vector` extension, which needs a database superuser.

## Rules for new apps
- Organization-owned models inherit `TenantModel`.
- Views use `TenantViewMixin` and set `permission`; add it to `organizations/permissions.py`.
- Forms must also limit related-object choices to the user's organization.
