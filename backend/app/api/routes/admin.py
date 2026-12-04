from fastapi import APIRouter, Depends, Query, Path
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_admin
from app.db.session import get_db
from app.services.admin_service import AdminService

from app.schemas.admin import (
    AdminDashboardResponse,
    AdminUsersResponse,
    AdminUserActionResponse,
    AdminDeleteUserResponse
)


router = APIRouter(
    prefix="/admin",
    tags=["Admin"]
)


# Dashboard Statistics

@router.get(
    "/dashboard",
    response_model=AdminDashboardResponse
)
def admin_dashboard(
    current_admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):

    service = AdminService(db)

    return {
        "message": "Welcome to Nexora AI Admin Dashboard",
        "name": current_admin.name,
        "email": current_admin.email,
        "role": current_admin.role,
        "metrics": service.get_dashboard_stats()
    }


# Registered Users List

@router.get(
    "/users",
    response_model=AdminUsersResponse
)
def get_users(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    current_admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):

    service = AdminService(db)

    users = service.get_users(
        offset=offset,
        limit=limit
    )

    return {
        "total": service.repository.count_total_users(),
        "offset": offset,
        "limit": limit,
        "users": users
    }


# Block User

@router.patch(
    "/users/{user_id}/block",
    response_model=AdminUserActionResponse
)
def block_user(
    user_id: int = Path(gt=0),
    current_admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):

    service = AdminService(db)

    return service.block_user(user_id)


# Unblock User

@router.patch(
    "/users/{user_id}/unblock",
    response_model=AdminUserActionResponse
)
def unblock_user(
    user_id: int = Path(gt=0),
    current_admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):

    service = AdminService(db)

    return service.unblock_user(user_id)


# Delete User

@router.delete(
    "/users/{user_id}",
    response_model=AdminDeleteUserResponse
)
def delete_user(
    user_id: int = Path(gt=0),
    current_admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):

    service = AdminService(db)

    return service.delete_user(user_id)