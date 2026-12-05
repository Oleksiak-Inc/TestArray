from dataclasses import dataclass

from app.backend.library.project_roles_library import PROJECT_ROLES
from app.database.model.projects.project_permissions import ProjectPermissions
from app.database.model.projects.project_role_permissions import ProjectRolePermissions
from app.database.model.projects.project_roles import ProjectRoles
from app.database.session import SessionLocal


@dataclass(frozen=True)
class ProjectRoleSeedSummary:
    roles_created: int
    roles_updated: int
    assignments_created: int
    assignments_removed: int


def seed_project_roles() -> ProjectRoleSeedSummary:
    with SessionLocal.begin() as db:
        requested_permission_codes = {
            permission.code
            for role_definition in PROJECT_ROLES
            for permission in role_definition.permissions
        }
        permissions = (
            db.query(ProjectPermissions)
            .filter(ProjectPermissions.code.in_(requested_permission_codes))
            .all()
        )
        permissions_by_code = {permission.code: permission for permission in permissions}
        missing_permission_codes = requested_permission_codes - permissions_by_code.keys()
        if missing_permission_codes:
            missing_codes = ", ".join(sorted(missing_permission_codes))
            raise RuntimeError(
                f"Cannot seed project roles; project permissions are missing: {missing_codes}"
            )

        roles_by_name = {
            role.name: role
            for role in db.query(ProjectRoles)
            .filter(
                ProjectRoles.name.in_(
                    role_definition.name for role_definition in PROJECT_ROLES
                )
            )
            .all()
        }
        roles_created = 0
        roles_updated = 0
        assignments_created = 0
        assignments_removed = 0

        for role_definition in PROJECT_ROLES:
            role = roles_by_name.get(role_definition.name)
            if role is None:
                role = ProjectRoles(
                    name=role_definition.name,
                    description=role_definition.description,
                    rank=1,
                )
                db.add(role)
                db.flush()
                roles_by_name[role_definition.name] = role
                roles_created += 1
            elif role.description != role_definition.description:
                role.description = role_definition.description
                roles_updated += 1

            existing_permission_ids = {
                permission_id
                for (permission_id,) in db.query(ProjectRolePermissions.permission_id)
                .filter(ProjectRolePermissions.role_id == role.id)
                .all()
            }
            requested_permission_ids = {
                permissions_by_code[permission.code].id
                for permission in role_definition.permissions
            }
            obsolete_permission_ids = existing_permission_ids - requested_permission_ids
            if obsolete_permission_ids:
                (
                    db.query(ProjectRolePermissions)
                    .filter(
                        ProjectRolePermissions.role_id == role.id,
                        ProjectRolePermissions.permission_id.in_(obsolete_permission_ids),
                    )
                    .delete(synchronize_session=False)
                )
                assignments_removed += len(obsolete_permission_ids)

            for permission in role_definition.permissions:
                permission_id = permissions_by_code[permission.code].id
                if permission_id in existing_permission_ids:
                    continue
                db.add(
                    ProjectRolePermissions(
                        role_id=role.id,
                        permission_id=permission_id,
                    )
                )
                existing_permission_ids.add(permission_id)
                assignments_created += 1

    return ProjectRoleSeedSummary(
        roles_created=roles_created,
        roles_updated=roles_updated,
        assignments_created=assignments_created,
        assignments_removed=assignments_removed,
    )