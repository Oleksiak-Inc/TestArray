

from sqlalchemy import and_, or_, true
from sqlalchemy.orm import Session

from app.database.model.projects.project_roles import ProjectRoles
from app.backend.schemas.projects.project_roles import (
    ProjectRoleFilterParams,
    ProjectRoleResponse,
)

class ProjectRoleService:
    def __init__(self, db: Session):
        self.db = db

    def query(
        self,
        queries: list[ProjectRoleFilterParams],
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ProjectRoleResponse]:
        if not queries:
            return []

        alternatives = []
        for request in queries:
            conditions = [
                getattr(ProjectRoles, field) == value
                for field, value in request.model_dump(
                    exclude_none=True
                ).items()
            ]
            alternatives.append(and_(*conditions) if conditions else true())

        roles = (
            self.db.query(ProjectRoles)
            .filter(or_(*alternatives))
            .order_by(ProjectRoles.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            ProjectRoleResponse(
                id=role.id,
                name=role.name,
                description=role.description,
            )
            for role in roles
        ]