#system imports
from sqlalchemy import and_, or_, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.backend.schemas.projects.clients import (
    ClientCreateServiceRequest,
    ClientFilterParams,
    ClientResponse,
    ClientUpdateRequest,
)
from app.database.model.projects.clients import Clients
from app.database.model.projects.projects import Projects
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.project_roles import ProjectRoles
from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.projects.projects import ProjectResponse

class ClientService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def query(
        self,
        queries: list[ClientFilterParams],
        *,
        user_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ClientResponse]:
        if not queries:
            return []

        has_scoped_client_permission = Clients.projects.any(
            Projects.id.in_(
                self.project_permission_queries.projects_with_permission(
                    user_id=user_id,
                    permission=ProjectPermission.PROJECT_READ_SCOPED,
                )
            )
        )
        alternatives = []
        for request in queries:
            conditions = [
                getattr(Clients, field) == value
                for field, value in request.model_dump(
                    exclude_none=True
                ).items()
            ]
            alternatives.append(and_(*conditions) if conditions else true())

        clients = (
            self.db.query(Clients)
            .filter(has_scoped_client_permission, or_(*alternatives))
            .order_by(Clients.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            ClientResponse(id=client.id, name=client.name)
            for client in clients
        ]
    
    def create(self, client_data: ClientCreateServiceRequest) -> ClientResponse:
        client = Clients(name=client_data.name)
        try:
            self.db.add(client)
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ValueError("Client with this name already exists.") from exc

        try:
            creator_role = (
                self.db.query(ProjectRoles)
                .filter(ProjectRoles.name == "creator")
                .one_or_none()
            )
            if creator_role is None:
                raise ValueError("Creator project role does not exist.")

            project_name = (
                client_data.project_name
                or f"{client_data.name}_workspace"
            )
            duplicate_project = (
                self.db.query(Projects.id)
                .filter(
                    Projects.name == project_name,
                    Projects.client_id == client.id,
                )
                .first()
            )
            if duplicate_project is not None:
                raise ValueError(
                    f"Cannot create project with this name: {project_name}"
                )

            project = Projects(
                name=project_name,
                client_id=client.id,
                creator_id=client_data.creator_id,
            )
            self.db.add(project)
            self.db.flush()
            self.db.add(
                ProjectMembers(
                    project_id=project.id,
                    user_id=client_data.creator_id,
                    role_id=creator_role.id,
                )
            )
            self.db.flush()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return ClientResponse(
            id=client.id,
            name=client.name,
            project=ProjectResponse(
                id=project.id,
                name=project.name,
                client_id=project.client_id,
                client_name=client.name,
                creator_id=project.creator_id,
            ),
        )

    def update(self, client_data: ClientUpdateRequest) -> ClientResponse:

        client = self.db.query(Clients).filter(Clients.id == client_data.id).first()
        if not client:
            raise ValueError("Client not found.")

        client.name = client_data.name
        try:
            self.db.commit()
            self.db.refresh(client)
        except IntegrityError as exc:
            self.db.rollback()
            raise ValueError("Client with this name already exists.") from exc
        return ClientResponse(
            id = client.id,
            name = client.name
        )
