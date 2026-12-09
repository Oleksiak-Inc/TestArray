# Database schema and migration guide

TestArray uses SQLAlchemy models and Alembic migrations against PostgreSQL.
This guide describes the checked-in migration chain and the repository's
current warning about schema authority. It does not claim that every current
model change has a corresponding migration.

## Current authority and caution

[`docs/architecture.md`](./architecture.md) records that Alembic may
intentionally lag model changes while the initial database design evolves,
and that recreating the initial migration is planned separately. Therefore:

- Do not infer that the checked-in migration head fully represents the
  current SQLAlchemy models.
- Do not use a model-only change as evidence that an existing database has
  been upgraded.
- Before applying migrations to valuable or production data, verify the
  database's recorded revision, inspect the complete migration chain and
  migration effects, and confirm the intended schema policy with the project
  maintainers.
- The repository does not currently document an approved production
  migration/release procedure or a model-to-database drift guarantee.

The migration `env.py` imports the SQLAlchemy metadata for Alembic support
and obtains its connection URL from application settings. If `DATABASE_URL`
is not explicitly set, the application safely constructs it from the
PostgreSQL connection fields in [`app/utils/config.py`](../app/utils/config.py).
The default URL placeholder in `alembic.ini` is replaced at runtime.

## Checked-in migration chain

The migration files currently declare this linear revision chain:

| Revision | Declared parent | Purpose |
|---|---|---|
| `732083047f44` | None | Initial schema. |
| `a6c931d40f27` | `732083047f44` | Add status background/detail colors. |
| `3189fb375c24` | `a6c931d40f27` | Add request event storage. |
| `c57a6e2b9d14` | `3189fb375c24` | Require each status to belong to a status set; upgrade stops if unassigned statuses exist. |
| `8f21c6a9d437` | `c57a6e2b9d14` | Move execution state into immutable revisions. |
| `d4b087e2c613` | `8f21c6a9d437` | Add platform-admin bootstrap state and audit records. |

This table reports declared revision metadata, not successful application to
any particular database. Confirm the installed revision in the target
environment before planning an upgrade.

## Inspecting and applying migrations

Run Alembic from the repository root with the correct application environment
and database settings. Useful inspection commands include:

```sh
alembic heads
alembic history
alembic current
```

To apply the checked-in chain to the configured database:

```sh
alembic upgrade head
```

In Docker Compose, the one-shot `migration` service runs `alembic upgrade
head` before logger and backend services start. Review `compose.yaml` and the
target environment's `DATABASE_URL` before invoking commands. `alembic
current` reports the database's recorded Alembic revision; it does not prove
that the database schema matches current SQLAlchemy models.

The migration requiring `statuses.status_set_id` to be populated explicitly
aborts if unassigned legacy statuses remain. Resolve data according to an
approved migration plan before retrying; do not bypass the guard by dropping
or guessing ownership of rows.

## Changing models and migrations

When schema policy is confirmed for the target environment:

1. Update SQLAlchemy models and related schemas/services deliberately.
2. Inspect the migration history and current database revision.
3. Generate or write the migration using the project's Alembic setup.
4. Review the migration operations and data transformations; autogenerate
   output is not proof of correctness.
5. Test upgrade and downgrade behavior against a disposable database where
   practical, and back up valuable data before applying an upgrade.
6. Apply the migration through the deployment's controlled release process.

The existing architecture documentation says the initial migration is
expected to be recreated separately. Confirm whether that work has happened
before editing, squashing, deleting, or reordering revisions. Rewriting
applied revisions can make databases with existing Alembic version records
unupgradeable or inconsistent.

## Backup and recovery

PostgreSQL data and uploaded attachment bytes are separate persistence
systems. Back up both and validate them together during recovery. Follow
[backend operations](./backend_operations.md) for the current Compose
storage locations and a logical dump example. Restore into an isolated target
first; no automated repository restore procedure is currently provided.

## Sources

- [Alembic environment](../app/database/alembic/env.py)
- [Alembic configuration](../alembic.ini)
- [SQLAlchemy database models](../app/database/model)
- [Migration files](../app/database/alembic/versions)
- [Backend architecture and schema-authority note](./architecture.md)
