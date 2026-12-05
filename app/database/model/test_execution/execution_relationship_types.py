from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship
from app.database.base import Base

class ExecutionRelationshipTypes(Base):
    __tablename__ = "execution_relationship_types"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)

    execution_relationships = relationship(
        "ExecutionRelationships",
        back_populates="relation_type",
        foreign_keys="ExecutionRelationships.relation_type_id",
    )