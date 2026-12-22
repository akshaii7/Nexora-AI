from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db.models.user import User


class UserRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_by_email(self, email: str) -> User | None:

        statement = select(User).where(
            User.email == email.strip().lower()
        )

        return self.db.execute(
            statement
        ).scalar_one_or_none()

    def get_by_id(self, user_id: int) -> User | None:

        return self.db.get(User, user_id)

    def create(
        self,
        name: str,
        email: str,
        password_hash: str,
        is_verified: bool = False,
    ) -> User:

        user = User(
            name=name.strip(),
            email=email.strip().lower(),
            password_hash=password_hash,
            role="USER",
            is_active=True,
            is_verified=is_verified,
        )

        try:

            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)

            return user

        except Exception:

            self.db.rollback()
            raise

    def mark_verified(self, user_id: int) -> User | None:
        user = self.db.get(User, user_id)
        if user is None:
            return None
        user.is_verified = True
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_unverified_pending(
        self,
        user_id: int,
        name: str,
        password_hash: str,
    ) -> User | None:
        user = self.db.get(User, user_id)
        if user is None or user.is_verified:
            return None
        user.name = name.strip()
        user.password_hash = password_hash
        self.db.commit()
        self.db.refresh(user)
        return user

    # Get registered users

    def get_all_users(
        self,
        offset: int = 0,
        limit: int = 100
    ) -> list[User]:

        statement = (
            select(User)
            .order_by(User.id.desc())
            .offset(offset)
            .limit(limit)
        )

        return list(
            self.db.scalars(statement).all()
        )

    # Total users count

    def count_total_users(self) -> int:

        statement = select(
            func.count(User.id)
        )

        return self.db.scalar(statement) or 0

    # Active users count

    def count_active_users(self) -> int:

        statement = select(
            func.count(User.id)
        ).where(
            User.is_active.is_(True)
        )

        return self.db.scalar(statement) or 0

    # Blocked users count

    def count_blocked_users(self) -> int:

        statement = select(
            func.count(User.id)
        ).where(
            User.is_active.is_(False)
        )

        return self.db.scalar(statement) or 0


        # Block or unblock normal user

    def update_user_status(
        self,
        user_id: int,
        is_active: bool
    ) -> User | None:

        try:

            statement = (
                select(User)
                .where(
                    User.id == user_id,
                    User.role == "USER"
                )
                .with_for_update()
            )

            user = self.db.scalar(statement)

            if user is None:

                self.db.rollback()
                return None

            user.is_active = is_active

            self.db.commit()
            self.db.refresh(user)

            return user

        except Exception:

            self.db.rollback()
            raise

    # Permanently delete normal user

    def delete_user(self, user_id: int) -> bool:

        try:

            statement = (
                select(User)
                .where(
                    User.id == user_id,
                    User.role == "USER"
                )
                .with_for_update()
            )

            user = self.db.scalar(statement)

            if user is None:

                self.db.rollback()
                return False

            self.db.delete(user)
            self.db.commit()

            return True

        except Exception:

            self.db.rollback()
            raise