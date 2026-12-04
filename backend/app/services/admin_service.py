from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.repositories.user_repository import UserRepository
from app.schemas.user import UserResponse


class AdminService:

    def __init__(self, db: Session):

        self.repository = UserRepository(db)

    # Dashboard statistics

    def get_dashboard_stats(self):

        return {
            "total_users": self.repository.count_total_users(),
            "active_users": self.repository.count_active_users(),
            "blocked_users": self.repository.count_blocked_users()
        }

    # Registered users list

    def get_users(
        self,
        offset: int = 0,
        limit: int = 100
    ) -> list[UserResponse]:

        users = self.repository.get_all_users(
            offset=offset,
            limit=limit
        )

        return [
            UserResponse.model_validate(user)
            for user in users
        ]

    # Validate user account

    def validate_user(self, user_id: int):

        user = self.repository.get_by_id(user_id)

        if user is None:

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        if user.role != "USER":

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Protected account cannot be modified"
            )

        return user

    # Block user

    def block_user(self, user_id: int):

        self.validate_user(user_id)

        user = self.repository.update_user_status(
            user_id=user_id,
            is_active=False
        )

        if user is None:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to block user"
            )

        return {
            "message": "User blocked successfully",
            "user": UserResponse.model_validate(user)
        }

    # Unblock user

    def unblock_user(self, user_id: int):

        self.validate_user(user_id)

        user = self.repository.update_user_status(
            user_id=user_id,
            is_active=True
        )

        if user is None:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to unblock user"
            )

        return {
            "message": "User unblocked successfully",
            "user": UserResponse.model_validate(user)
        }

    # Delete user

    def delete_user(self, user_id: int):

        self.validate_user(user_id)

        try:

            deleted = self.repository.delete_user(user_id)

        except IntegrityError:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot delete user with related records"
            )

        if not deleted:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to delete user"
            )

        return {
            "message": "User deleted successfully",
            "user_id": user_id
        }