

from sqlalchemy import and_, or_, true
from sqlalchemy.orm import Session

from app.database.model.projects.project_roles import ProjectRoles
from app.backend.schemas.projects.project_roles import (
    ProjectRoleQueryServiceRequest,
    ProjectRoleResponse,
)

class ProjectRoleService:
    def __init__(self, db: Session):
        self.db = db

    def query(
        self,
        request: ProjectRoleQueryServiceRequest,
    ) -> list[ProjectRoleResponse]:
        queries = request.queries
        if not queries:
            return []

        alternatives = []
        for filter_request in queries:
            conditions = [
                getattr(ProjectRoles, field) == value
                for field, value in filter_request.model_dump(
                    exclude_none=True
                ).items()
            ]
            alternatives.append(and_(*conditions) if conditions else true())

        roles = (
            self.db.query(ProjectRoles)
            .filter(or_(*alternatives))
            .order_by(ProjectRoles.id)
            .offset(request.offset)
            .limit(request.limit)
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