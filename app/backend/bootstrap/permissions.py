from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.backend.library.permissions_library import PLATFORM_PERMISSIONS, PROJECT_PERMISSIONS
from app.database.model.identity.platform_permissions import PlatformPermissions
from app.database.model.projects.project_permissions import ProjectPermissions
from app.database.session import SessionLocal


@dataclass(frozen=True)
class SeedSummary:
    created: int
    updated: int
    unchanged: int
    obsolete: int


def seed_catalog(db: Session, model: type, definitions: tuple) -> SeedSummary:
    existing = {row.code: row for row in db.query(model).all()}
    catalog_codes = {definition.code for definition in definitions}
    created = 0
    updated = 0
    unchanged = 0

    for definition in definitions:
        row = existing.get(definition.code)
        if row is None:
            db.add(model(code=definition.code, description=definition.description))
            created += 1
        elif row.description != definition.description:
            row.description = definition.description
            updated += 1
        else:
            unchanged += 1

    return SeedSummary(
        created=created,
        updated=updated,
        unchanged=unchanged,
        obsolete=len(existing.keys() - catalog_codes),
    )


def seed_permission_catalogs() -> dict[str, SeedSummary]:
    with SessionLocal.begin() as db:
        return {
            "platform": seed_catalog(db, PlatformPermissions, PLATFORM_PERMISSIONS),
            "project": seed_catalog(db, ProjectPermissions, PROJECT_PERMISSIONS),
        }