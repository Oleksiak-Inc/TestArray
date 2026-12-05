from dataclasses import dataclass

from app.backend.library.environment_shapes_library import ENVIRONMENT_SHAPE
from app.database.model.test_catalog.environment_shapes import EnvironmentShapes
from app.database.session import SessionLocal


@dataclass(frozen=True)
class EnvironmentShapeSeedSummary:
    shapes_created: int


def seed_environment_shapes() -> EnvironmentShapeSeedSummary:
    with SessionLocal.begin() as db:
        existing_shapes = (
            db.query(EnvironmentShapes.environment_shape).all()
        )
        shape_exists = any(
            shape == ENVIRONMENT_SHAPE
            for (shape,) in existing_shapes
        )
        if not shape_exists:
            db.add(
                EnvironmentShapes(
                    environment_shape=ENVIRONMENT_SHAPE,
                )
            )

    return EnvironmentShapeSeedSummary(
        shapes_created=0 if shape_exists else 1,
    )
