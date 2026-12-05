from sqlalchemy.orm import Query, Session

from app.backend.library.permissions_library import ProjectPermission
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.project_permissions import ProjectPermissions
from app.database.model.projects.project_role_permissions import ProjectRolePermissions
from app.database.model.projects.project_roles import ProjectRoles


class ProjectPermissionDenied(ValueError):
    """Raised when a user lacks a project-scoped permission."""


class ProjectPermissionQueries:
    def __init__(self, db: Session):
        self.db = db

    def projects_with_permission(
        self,
        user_id: int,
        permission: ProjectPermission,
    ) -> Query[int]:
        return (
            self.db.query(ProjectMembers.project_id)
            .join(ProjectRoles, ProjectRoles.id == ProjectMembers.role_id)
            .join(
                ProjectRolePermissions,
                ProjectRolePermissions.role_id == ProjectRoles.id,
            )
            .join(
                ProjectPermissions,
                ProjectPermissions.id == ProjectRolePermissions.permission_id,
            )
            .filter(
                ProjectMembers.user_id == user_id,
                ProjectPermissions.code == permission.code,
            )
        )

    def require_projects(
        self,
        project_ids: set[int],
        user_id: int,
        permission: ProjectPermission,
    ) -> None:
        if not project_ids:
            return
        allowed_project_ids = {
            project_id
            for (project_id,) in self.projects_with_permission(
                user_id=user_id,
                permission=permission,
            )
            .filter(ProjectMembers.project_id.in_(project_ids))
            .distinct()
            .all()
        }
        unauthorized_project_ids = project_ids - allowed_project_ids
        if unauthorized_project_ids:
            raise ProjectPermissionDenied(
                "User does not have the required project permission for "
                f"projects: {sorted(unauthorized_project_ids)}"
            )
