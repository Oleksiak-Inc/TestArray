from sqlalchemy import and_, or_, true
from sqlalchemy.orm import Session, selectinload

from app.backend.schemas.test_catalog.statuses import (
    StatusActionResponse,
    StatusPopulateRequest,
)
from app.backend.schemas.test_catalog.status_sets import (
    StatusSetCreateRequest,
    StatusSetFilterParams,
    StatusSetResponse,
)
from app.backend.services.utils.service import BaseOperations
from app.database.model.test_catalog.statuses import Statuses
from app.database.model.test_catalog.status_sets import StatusSets


class StatusesService(BaseOperations):
    """Manage status sets; create and populate keep the first duplicate name.

    Their response includes only unique statuses and may be shorter than the
    submitted list. Callers must validate duplicates if they need a one-to-one
    correspondence between submitted and returned statuses.
    """

    def __init__(self, db: Session):
        super().__init__(db)

    def query(
        self,
        queries: list[StatusSetFilterParams],
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StatusSetResponse]:
        if not queries:
            return []

        alternatives = []
        for request in queries:
            conditions = [
                getattr(StatusSets, field) == value
                for field, value in request.model_dump(
                    exclude_none=True
                ).items()
            ]
            alternatives.append(and_(*conditions) if conditions else true())

        status_sets = (
            self.db.query(StatusSets)
            .options(selectinload(StatusSets.statuses))
            .filter(or_(*alternatives))
            .order_by(StatusSets.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            StatusSetResponse(
                id=status_set.id,
                name=status_set.name,
                statuses=[
                    {
                        "id": status.id,
                        "name": status.name,
                        "description": status.description,
                        "background_color": status.background_color,
                        "detail_color": status.detail_color,
                    }
                    for status in sorted(
                        status_set.statuses,
                        key=lambda status: status.id,
                    )
                ],
            )
            for status_set in status_sets
        ]

    def create(
        self,
        status_set_create_request: StatusSetCreateRequest,
    ) -> list[StatusActionResponse]:
        if (
            self.db.query(StatusSets.id)
            .filter(StatusSets.name == status_set_create_request.name)
            .first()
            is not None
        ):
            raise ValueError("Status set already exists.")

        statuses_by_name = {
            request.name: request
            for request in reversed(status_set_create_request.statuses)
        }
        unique_statuses = [
            statuses_by_name[name]
            for name in dict.fromkeys(
                request.name for request in status_set_create_request.statuses
            )
        ]

        try:
            status_set = StatusSets(name=status_set_create_request.name)
            self.db.add(status_set)
            self.db.flush()

            statuses = [
                Statuses(
                    status_set_id=status_set.id,
                    name=request.name,
                    description=request.description,
                    background_color=request.background_color,
                    detail_color=request.detail_color,
                )
                for request in unique_statuses
            ]
            self.db.add_all(statuses)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return [
            StatusActionResponse(
                status_set_id=status_set.id,
                status_set_name=status_set.name,
                status_id=status.id,
                status_name=status.name,
                status_description=status.description,
                background_color=status.background_color,
                detail_color=status.detail_color,
            )
            for status in statuses
        ]

    def populate(
        self,
        statuses_populate_request: StatusPopulateRequest,
    ) -> list[StatusActionResponse]:
        status_set = (
            self.db.query(StatusSets)
            .filter(StatusSets.id == statuses_populate_request.status_set_id)
            .first()
        )
        if status_set is None:
            raise ValueError("Status set does not exist.")

        statuses_by_name = {
            request.name: request
            for request in reversed(statuses_populate_request.statuses)
        }
        unique_statuses = [
            statuses_by_name[name]
            for name in dict.fromkeys(
                request.name for request in statuses_populate_request.statuses
            )
        ]
        unique_names = set(statuses_by_name)

        if unique_names and (
            self.db.query(Statuses.id)
            .filter(
                Statuses.status_set_id == status_set.id,
                Statuses.name.in_(unique_names),
            )
            .first()
            is not None
        ):
            raise ValueError(
                "A status with one of these names already exists in the set."
            )

        try:
            statuses = [
                Statuses(
                    status_set_id=status_set.id,
                    name=request.name,
                    description=request.description,
                    background_color=request.background_color,
                    detail_color=request.detail_color,
                )
                for request in unique_statuses
            ]
            self.db.add_all(statuses)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return [
            StatusActionResponse(
                status_set_id=status_set.id,
                status_set_name=status_set.name,
                status_id=status.id,
                status_name=status.name,
                status_description=status.description,
                background_color=status.background_color,
                detail_color=status.detail_color,
            )
            for status in statuses
        ]
