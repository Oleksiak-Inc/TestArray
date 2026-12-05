from sqlalchemy import and_, or_, true, tuple_
from sqlalchemy.orm import Session

from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.projects.project_members import (
    ProjectMemberAssignmentServiceRequest,
    ProjectMemberFilterParams,
    ProjectMemberJoinResponse,
    ProjectMemberResponse,
    ProjectMemberRolesUpdateServiceRequest,
)
from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.database.model.identity.users import Users
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.project_roles import ProjectRoles
from app.database.model.projects.projects import Projects


class ProjectMembersService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def query(
        self,
        queries: list[ProjectMemberFilterParams],
        *,
        requester_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ProjectMemberJoinResponse]:
        if not queries:
            return []

        allowed_projects = self.project_permission_queries.projects_with_permission(
            user_id=requester_id,
            permission=ProjectPermission.PROJECT_MEMBER_READ_SCOPED,
        )
        query = (
            self.db.query(
                ProjectMembers.project_id,
                ProjectMembers.user_id,
                ProjectMembers.role_id,
                Projects.name.label("project_name"),
                Users.first_name.label("user_first_name"),
                Users.last_name.label("user_last_name"),
                Users.email.label("user_email"),
                ProjectRoles.name.label("role_name"),
            )
            .join(Projects, Projects.id == ProjectMembers.project_id)
            .join(Users, Users.id == ProjectMembers.user_id)
            .join(ProjectRoles, ProjectRoles.id == ProjectMembers.role_id)
            .filter(ProjectMembers.project_id.in_(allowed_projects))
        )
        alternatives = []
        for request in queries:
            conditions = [
                getattr(ProjectMembers, field).in_(values)
                for field, values in request.model_dump(
                    exclude_none=True
                ).items()
            ]
            alternatives.append(and_(*conditions) if conditions else true())
        query = query.filter(or_(*alternatives))

        members = (
            query.order_by(
                ProjectMembers.project_id,
                ProjectMembers.user_id,
                ProjectMembers.role_id,
            )
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            ProjectMemberJoinResponse(
                project_id=member.project_id,
                user_id=member.user_id,
                role_id=member.role_id,
                project_name=member.project_name,
                user_first_name=member.user_first_name,
                user_last_name=member.user_last_name,
                user_email=member.user_email,
                role_name=member.role_name,
            )
            for member in members
        ]

    def assign_users(
        self,
        request: ProjectMemberAssignmentServiceRequest,
    ) -> list[ProjectMemberResponse]:
        actions = request.actions
        if not actions:
            return []

        project_ids = {action.project_id for action in actions}
        user_ids = {action.user_id for action in actions}
        role_ids = {action.role_id for action in actions}

        existing_project_ids = {
            project_id
            for (project_id,) in self.db.query(Projects.id)
            .filter(Projects.id.in_(project_ids))
            .all()
        }
        if project_ids - existing_project_ids:
            raise ValueError("No projects found.")

        existing_user_ids = {
            user_id
            for (user_id,) in self.db.query(Users.id)
            .filter(Users.id.in_(user_ids))
            .all()
        }
        if user_ids - existing_user_ids:
            raise ValueError("No users found.")

        existing_role_ids = {
            role_id
            for (role_id,) in self.db.query(ProjectRoles.id)
            .filter(ProjectRoles.id.in_(role_ids))
            .all()
        }
        if role_ids - existing_role_ids:
            raise ValueError("No project roles found.")

        self.project_permission_queries.require_projects(
            project_ids,
            request.requester_id,
            ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
        )

        requested_assignments = {
            (action.project_id, action.user_id, action.role_id)
            for action in actions
        }
        existing_assignments = set(
            self.db.query(
                ProjectMembers.project_id,
                ProjectMembers.user_id,
                ProjectMembers.role_id,
            )
            .filter(
                tuple_(
                    ProjectMembers.project_id,
                    ProjectMembers.user_id,
                    ProjectMembers.role_id,
                ).in_(requested_assignments)
            )
            .all()
        )

        assigned_members: list[ProjectMemberResponse] = []
        seen_assignments = set()
        for action in actions:
            assignment_key = (action.project_id, action.user_id, action.role_id)
            if assignment_key in existing_assignments or assignment_key in seen_assignments:
                continue
            seen_assignments.add(assignment_key)
            self.db.add(
                ProjectMembers(
                    project_id=action.project_id,
                    user_id=action.user_id,
                    role_id=action.role_id,
                )
            )
            assigned_members.append(
                ProjectMemberResponse(
                    project_id=action.project_id,
                    user_id=action.user_id,
                    role_id=action.role_id,
                )
            )

        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return assigned_members

    def replace_user_roles(
        self,
        request: ProjectMemberRolesUpdateServiceRequest,
    ) -> list[ProjectMemberResponse]:
        existing_project = (
            self.db.query(Projects.id)
            .filter(Projects.id == request.project_id)
            .first()
        )
        if existing_project is None:
            raise ValueError("No projects found.")

        existing_user = (
            self.db.query(Users.id)
            .filter(Users.id == request.user_id)
            .first()
        )
        if existing_user is None:
            raise ValueError("No users found.")

        requested_role_ids = set(request.role_ids)
        existing_role_ids = {
            role_id
            for (role_id,) in self.db.query(ProjectRoles.id)
            .filter(ProjectRoles.id.in_(requested_role_ids))
            .all()
        }
        if requested_role_ids - existing_role_ids:
            raise ValueError("No project roles found.")

        self.project_permission_queries.require_projects(
            {request.project_id},
            request.requester_id,
            ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
        )

        assigned_role_ids = {
            role_id
            for (role_id,) in self.db.query(ProjectMembers.role_id)
            .filter(
                ProjectMembers.project_id == request.project_id,
                ProjectMembers.user_id == request.user_id,
            )
            .all()
        }

        removed_role_ids = assigned_role_ids - requested_role_ids
        if removed_role_ids:
            self.db.query(ProjectMembers).filter(
                ProjectMembers.project_id == request.project_id,
                ProjectMembers.user_id == request.user_id,
                ProjectMembers.role_id.in_(removed_role_ids),
            ).delete(synchronize_session=False)

        for role_id in requested_role_ids - assigned_role_ids:
            self.db.add(
                ProjectMembers(
                    project_id=request.project_id,
                    user_id=request.user_id,
                    role_id=role_id,
                )
            )

        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return [
            ProjectMemberResponse(
                project_id=request.project_id,
                user_id=request.user_id,
                role_id=role_id,
            )
            for role_id in sorted(requested_role_ids)
        ]
