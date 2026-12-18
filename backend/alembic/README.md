# Database migrations

The Alembic environment is configured to use the async PostgreSQL URL from `DATABASE_URL`, import the complete SQLAlchemy metadata, and keep the Alembic version table and application objects in the `native_hunter` schema.

## Generate the first revision safely

Do this against a disposable/isolated PostgreSQL database, not the production database:

```bash
cd backend
alembic revision --autogenerate -m "initial native hunter schema"
```

Review the generated revision carefully. It must create only objects in `native_hunter`, include all expected foreign keys and indexes, and must not drop or alter objects in `public`.

Then test both directions against the disposable database:

```bash
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

Only after reviewing the generated SQL and verifying the isolated test should the migration be committed. Production migration execution is a separate, explicitly approved operation after a backup and schema inventory.

## Important

No migration is intentionally committed yet. A no-op revision would make `alembic upgrade head` appear successful while creating no tables, and a metadata-driven migration would not be a stable historical snapshot. Generate and review a concrete autogenerate revision using an isolated PostgreSQL instance before deploying it.
