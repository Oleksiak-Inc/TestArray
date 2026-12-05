from typing import Any, Self
from sqlalchemy.orm import Session


class BaseOperations:
    def __init__(self, db: Session):
        self.db = db

    def commit(self) -> Self:
        """Commit all pending changes in the current transaction."""
        self.db.commit()
        return self

    def rollback(self) -> Self:
        """Roll back the current transaction."""
        self.db.rollback()
        return self

    def flush(self) -> Self:
        """
        Send pending changes to the database without committing.

        Useful when database-generated values are needed before committing.
        """
        self.db.flush()
        return self

    def refresh(self, instance: Any) -> Self:
        """Reload an instance from the database."""
        self.db.refresh(instance)
        return self

    def add(self, instance: Any) -> Self:
        """
        Add an existing model instance to the current session.

        Does not commit.
        """
        self.db.add(instance)
        return self

    def delete(self, instance: Any) -> Self:
        """
        Mark an existing model instance for deletion.

        Does not commit.
        """
        self.db.delete(instance)
        return self