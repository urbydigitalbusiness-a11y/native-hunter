# Database migrations

The Alembic environment reads the async PostgreSQL URL from `DATABASE_URL`. The Alembic version table and all application tables live in the dedicated `native_hunter` schema.

## Migration policy

- Historical revisions are immutable snapshots. The initial revision uses explicit, schema-qualified SQL DDL and does not import the current ORM models.
- Future model changes must be represented by new Alembic revisions.
- Generate and test revisions only against a disposable or isolated PostgreSQL database, never production.
- Review generated SQL to ensure it affects only `native_hunter`; do not alter objects in `public`.

## Validate migrations

Run from `backend` against a disposable database configured through `DATABASE_URL`:

```bash
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

The GitHub Actions workflow performs this upgrade/downgrade/re-upgrade cycle on a disposable PostgreSQL 16 service and verifies the expected revision and schema objects.

Production migration execution is a separate operation and requires an explicit approval, a verified backup, and a schema inventory. The application deployment does not run migrations automatically.
