from sqlalchemy import Column, Integer, String
from app.database.base import Base
from sqlalchemy.orm import relationship

class Clients(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), unique=True, nullable=False) 

    projects = relationship(
        "Projects",
        back_populates="client",
        foreign_keys="Projects.client_id"
    )
