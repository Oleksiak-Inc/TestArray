

# app imports
from app.backend.schemas.projects.projects import (
    ProjectUserResponse,
    ProjectCreateServiceRequest,
    ProjectFilterParams,
    ProjectUserFilterParams,
    ProjectResponse,
)
from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.projects import Projects
from app.database.model.projects.project_roles import ProjectRoles
from app.database.model.identity.users import Users
from app.backend.library.permissions_library import ProjectPermission
from sqlalchemy import and_, or_, true
from sqlalchemy.orm import Session, joinedload


class ProjectService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def query(
        self,
        queries: list[ProjectFilterParams],
        *,
        user_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ProjectResponse]:
        if not queries:
            return []

        has_scoped_project_permission = Projects.id.in_(
            self.project_permission_queries.projects_with_permission(
                user_id=user_id,
                permission=ProjectPermission.PROJECT_READ_SCOPED,
            )
        )
        alternatives = []
        for request in queries:
            conditions = [
                getattr(Projects, field) == value
                for field, value in request.model_dump(
                    exclude_none=True
                ).items()
            ]
            alternatives.append(and_(*conditions) if conditions else true())

        projects = (
            self.db.query(Projects)
            .options(joinedload(Projects.client))
            .filter(has_scoped_project_permission, or_(*alternatives))
            .order_by(Projects.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            ProjectResponse(
                id=project.id,
                name=project.name,
                client_id=project.client_id,
                client_name=project.client.name,
                creator_id=project.creator_id,
            )
            for project in projects
        ]

    def query_users(
        self,
        queries: list[ProjectUserFilterParams],
        *,
        requester_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ProjectUserResponse]:
        if not queries:
            return []

        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=requester_id,
            permission=ProjectPermission.PROJECT_MEMBER_READ_SCOPED,
        )
        alternatives = []
        for request in queries:
            conditions = []
            if request.project_id is not None:
                conditions.append(
                    ProjectMembers.project_id.in_(request.project_id)
                )
            alternatives.append(and_(*conditions) if conditions else true())

        users = (
            self.db.query(Users)
            .join(ProjectMembers, ProjectMembers.user_id == Users.id)
            .filter(
                ProjectMembers.project_id.in_(accessible_project_ids),
                or_(*alternatives),
            )
            .distinct()
            .order_by(Users.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            ProjectUserResponse(
                id=user.id,
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
            )
            for user in users
        ]


    def create(
        self,
        project_create_request: ProjectCreateServiceRequest,
    ) -> ProjectResponse:
        try:
            creator_role = (
                self.db.query(ProjectRoles)
                .filter(ProjectRoles.name == "creator")
                .one_or_none()
            )
            if creator_role is None:
                raise ValueError("Creator project role does not exist.")

            duplicate = (
                self.db.query(Projects.id)
                .filter(
                    Projects.name == project_create_request.name,
                    Projects.client_id == project_create_request.client_id,
                )
                .first()
            )
            if duplicate is not None:
                #EDIT:
                #The error should not say the the project exist for the specified client, because that would be a security issue. 
                #The error should be generic and not give away information about the existence of the project.
                raise ValueError(
                    f"Cannot create project with this name: {project_create_request.name}"
                )

            project = Projects(
                name=project_create_request.name,
                client_id=project_create_request.client_id,
                creator_id=project_create_request.creator_id,
            )
            self.db.add(project)
            self.db.flush()
            self.db.add(
                ProjectMembers(
                    project_id=project.id,
                    user_id=project_create_request.creator_id,
                    role_id=creator_role.id,
                )
            )
            self.db.flush()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return ProjectResponse(
            id=project.id,
            name=project.name,
            client_id=project.client_id,
            client_name=project.client.name,
            creator_id=project.creator_id,
        )