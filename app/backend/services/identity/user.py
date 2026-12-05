#system imports
from sqlalchemy import and_, func, or_, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

#app imports
from app.utils.security.password import PasswordHasher
from app.database.model.identity.users import Users
from app.backend.schemas.identity.user import (
    UserCreateRequest,
    UserUpdateRequest,
    UserPasswordUpdateRequest,
    UserFilterParams,
    UserResponse,
)

class UserService:
    def __init__(self, db: Session):
        self.db = db

    def search_by_email_prefix(
        self,
        email_prefix: str,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[UserResponse]:
        prefix = email_prefix.strip().lower()
        if not prefix:
            return []

        users = (
            self.db.query(Users)
            .filter(
                Users.active.is_(True),
                func.lower(Users.email).startswith(prefix, autoescape=True),
            )
            .order_by(Users.email, Users.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            UserResponse(
                id=user.id,
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
                active=user.active,
                created_at=user.created_at,
                last_login_at=user.last_login_at,
            )
            for user in users
        ]

    def query(
        self,
        queries: list[UserFilterParams],
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[UserResponse]:
        if not queries:
            return []

        alternatives = []
        for request in queries:
            filters = request.model_dump(exclude_none=True)
            conditions = []
            for field, value in filters.items():
                if field == "email":
                    value = str(value).lower()
                conditions.append(getattr(Users, field) == value)
            alternatives.append(and_(*conditions) if conditions else true())

        users = (
            self.db.query(Users)
            .filter(or_(*alternatives))
            .order_by(Users.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            UserResponse(
                id=user.id,
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
                active=user.active,
                created_at=user.created_at,
                last_login_at=user.last_login_at,
            )
            for user in users
        ]

    def create_in_transaction(self, user_create: UserCreateRequest) -> Users:
        email = str(user_create.email).lower()
        if self.db.query(Users.id).filter(Users.email == email).first():
            raise ValueError(f"User with email '{email}' already exists.")

        user = Users(
            first_name=user_create.first_name,
            last_name=user_create.last_name,
            email=email,
            password=PasswordHasher.hash(user_create.password),
        )
        self.db.add(user)
        self.db.flush()
        return user

    def create(self, user_create: UserCreateRequest) -> UserResponse:

        email = str(user_create.email).lower()
        user = self.db.query(Users).filter(Users.email == email).first()
        if user:
            raise ValueError(f"User with email '{email}' already exists.")

        password_hash = PasswordHasher.hash(user_create.password)

        user = Users(
            first_name=user_create.first_name,
            last_name=user_create.last_name,
            email=email,
            password=password_hash
        )
        
        try:
            self.db.add(user)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ValueError(f"User with email '{email}' already exists.") from exc
        
        return UserResponse(
            id=user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            active=user.active,
            created_at=user.created_at,
            last_login_at=user.last_login_at
        )

    def update(self, user_update: UserUpdateRequest) -> UserResponse:
        user = self.db.query(Users).filter(Users.id == user_update.id).first()
        if not user:
            raise ValueError("User not found.")

        update_data = user_update.model_dump(exclude_unset=True, exclude={"id"})
        for field, value in update_data.items():
            setattr(user, field, value)

        self.db.commit()

        return UserResponse(
            id=user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            active=user.active,
            created_at=user.created_at,
            last_login_at=user.last_login_at
        )

    def update_password(self, password_update: UserPasswordUpdateRequest) -> UserResponse:
        user = self.db.query(Users).filter(Users.id == password_update.id).first()
        if not user:
            raise ValueError("User not found.")

        user.password = PasswordHasher.hash(password_update.password)
        self.db.commit()

        return UserResponse(
            id=user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            active=user.active,
            created_at=user.created_at,
            last_login_at=user.last_login_at
        )
