from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from sqlalchemy import and_, or_, true
from sqlalchemy.orm import Session

from app.backend.schemas.test_catalog.environment_shapes import (
    EnvironmentShapeCreateRequest,
    EnvironmentShapeDeleteRequest,
    EnvironmentShapeQueryServiceRequest,
    EnvironmentShapeResponse,
    EnvironmentShapeUpdateRequest,
)
from app.database.model.test_catalog.environment_shapes import EnvironmentShapes
from app.database.model.test_catalog.test_case_versions import TestCaseVersions


class EnvironmentShapesService:
    def __init__(self, db: Session):
        self.db = db

    def query(
        self,
        request: EnvironmentShapeQueryServiceRequest,
    ) -> list[EnvironmentShapeResponse]:
        if not request.queries:
            return []

        alternatives = []
        for query_request in request.queries:
            conditions = []
            if query_request.environment_shape_ids is not None:
                conditions.append(
                    EnvironmentShapes.id.in_(query_request.environment_shape_ids)
                )
            if query_request.environment_shape is not None:
                conditions.append(
                    EnvironmentShapes.environment_shape
                    == query_request.environment_shape
                )
            alternatives.append(and_(*conditions) if conditions else true())

        shapes = (
            self.db.query(EnvironmentShapes)
            .filter(or_(*alternatives))
            .order_by(EnvironmentShapes.id)
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        return [
            EnvironmentShapeResponse(
                id=shape.id,
                environment_shape=shape.environment_shape,
            )
            for shape in shapes
        ]

    def create(
        self,
        request: EnvironmentShapeCreateRequest,
    ) -> EnvironmentShapeResponse:
        contract = request.environment_shape
        try:
            Draft202012Validator.check_schema(contract)
        except SchemaError as exc:
            raise ValueError(
                f"Invalid environment-shape schema: {exc.message}"
            ) from exc

        if contract.get("type") != "object":
            raise ValueError("An environment shape must describe a JSON object.")
        properties = contract.get("properties")
        if not isinstance(properties, dict):
            raise ValueError("An environment shape must define a properties object.")
        if contract.get("additionalProperties") is not False:
            raise ValueError(
                "Environment-shape objects must reject additional properties."
            )

        for property_name, property_schema in properties.items():
            if not isinstance(property_schema, dict):
                raise ValueError(
                    f"Environment property {property_name!r} must have a schema."
                )
            if property_schema.get("x-mutability") not in {"mutable", "immutable"}:
                raise ValueError(
                    f"Environment property {property_name!r} must specify "
                    "x-mutability as mutable or immutable."
                )

        schemas_to_check: list[Any] = [contract]
        while schemas_to_check:
            schema_node = schemas_to_check.pop()
            if isinstance(schema_node, dict):
                schema_type = schema_node.get("type")
                is_object_schema = (
                    schema_type == "object"
                    or (
                        isinstance(schema_type, list)
                        and "object" in schema_type
                    )
                    or "properties" in schema_node
                )
                if (
                    is_object_schema
                    and schema_node.get("additionalProperties") is not False
                ):
                    raise ValueError(
                        "Every object in an environment shape must reject "
                        "additional properties."
                    )
                schemas_to_check.extend(schema_node.values())
            elif isinstance(schema_node, list):
                schemas_to_check.extend(schema_node)
        existing_shapes = (
            self.db.query(EnvironmentShapes)
            .filter(
                EnvironmentShapes.environment_shape
                == request.environment_shape
            )
            .all()
        )
        if existing_shapes:
            raise ValueError("An identical environment shape already exists.")

        shape = EnvironmentShapes(
            environment_shape=request.environment_shape,
        )
        try:
            self.db.add(shape)
            self.db.flush()
            response = EnvironmentShapeResponse(
                id=shape.id,
                environment_shape=shape.environment_shape,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def update(
        self,
        request: EnvironmentShapeUpdateRequest,
    ) -> EnvironmentShapeResponse:
        contract = request.environment_shape
        try:
            Draft202012Validator.check_schema(contract)
        except SchemaError as exc:
            raise ValueError(
                f"Invalid environment-shape schema: {exc.message}"
            ) from exc

        if contract.get("type") != "object":
            raise ValueError("An environment shape must describe a JSON object.")
        properties = contract.get("properties")
        if not isinstance(properties, dict):
            raise ValueError("An environment shape must define a properties object.")
        if contract.get("additionalProperties") is not False:
            raise ValueError(
                "Environment-shape objects must reject additional properties."
            )

        for property_name, property_schema in properties.items():
            if not isinstance(property_schema, dict):
                raise ValueError(
                    f"Environment property {property_name!r} must have a schema."
                )
            if property_schema.get("x-mutability") not in {"mutable", "immutable"}:
                raise ValueError(
                    f"Environment property {property_name!r} must specify "
                    "x-mutability as mutable or immutable."
                )

        schemas_to_check: list[Any] = [contract]
        while schemas_to_check:
            schema_node = schemas_to_check.pop()
            if isinstance(schema_node, dict):
                schema_type = schema_node.get("type")
                is_object_schema = (
                    schema_type == "object"
                    or (
                        isinstance(schema_type, list)
                        and "object" in schema_type
                    )
                    or "properties" in schema_node
                )
                if (
                    is_object_schema
                    and schema_node.get("additionalProperties") is not False
                ):
                    raise ValueError(
                        "Every object in an environment shape must reject "
                        "additional properties."
                    )
                schemas_to_check.extend(schema_node.values())
            elif isinstance(schema_node, list):
                schemas_to_check.extend(schema_node)
        shape = (
            self.db.query(EnvironmentShapes)
            .filter(EnvironmentShapes.id == request.environment_shape_id)
            .with_for_update()
            .first()
        )
        if shape is None:
            raise ValueError("Environment shape does not exist.")
        is_referenced = (
            self.db.query(TestCaseVersions.id)
            .filter(
                TestCaseVersions.environment_shape_id == shape.id
            )
            .first()
        )
        if is_referenced is not None:
            raise ValueError(
                "A shape referenced by a test-case version cannot be edited."
            )
        duplicate = (
            self.db.query(EnvironmentShapes.id)
            .filter(
                EnvironmentShapes.id != shape.id,
                EnvironmentShapes.environment_shape
                == request.environment_shape,
            )
            .first()
        )
        if duplicate is not None:
            raise ValueError("An identical environment shape already exists.")

        shape.environment_shape = request.environment_shape
        response = EnvironmentShapeResponse(
            id=shape.id,
            environment_shape=shape.environment_shape,
        )
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def delete(
        self,
        request: EnvironmentShapeDeleteRequest,
    ) -> EnvironmentShapeResponse:
        shape = (
            self.db.query(EnvironmentShapes)
            .filter(EnvironmentShapes.id == request.environment_shape_id)
            .with_for_update()
            .first()
        )
        if shape is None:
            raise ValueError("Environment shape does not exist.")
        is_referenced = (
            self.db.query(TestCaseVersions.id)
            .filter(
                TestCaseVersions.environment_shape_id == shape.id
            )
            .first()
        )
        if is_referenced is not None:
            raise ValueError(
                "A shape referenced by a test-case version cannot be deleted."
            )

        response = EnvironmentShapeResponse(
            id=shape.id,
            environment_shape=shape.environment_shape,
        )
        try:
            self.db.delete(shape)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response
