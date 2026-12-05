from dataclasses import dataclass

from app.backend.library.execution_relationships_library import (
    EXECUTION_RELATIONSHIP_TYPES,
)
from app.database.model.test_execution.execution_relationship_types import (
    ExecutionRelationshipTypes,
)
from app.database.session import SessionLocal


@dataclass(frozen=True)
class ExecutionRelationshipTypeSeedSummary:
    types_created: int


def seed_execution_relationship_types() -> ExecutionRelationshipTypeSeedSummary:
    with SessionLocal.begin() as db:
        existing_names = {
            name
            for (name,) in db.query(ExecutionRelationshipTypes.name)
            .filter(
                ExecutionRelationshipTypes.name.in_(
                    EXECUTION_RELATIONSHIP_TYPES
                )
            )
            .all()
        }
        missing_names = [
            name
            for name in EXECUTION_RELATIONSHIP_TYPES
            if name not in existing_names
        ]
        db.add_all(
            ExecutionRelationshipTypes(name=name)
            for name in missing_names
        )

    return ExecutionRelationshipTypeSeedSummary(types_created=len(missing_names))
