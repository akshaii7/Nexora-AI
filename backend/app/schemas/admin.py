from pydantic import BaseModel, Field

from app.schemas.user import UserResponse


# Dashboard Statistics

class DashboardMetrics(BaseModel):

    total_users: int = Field(ge=0)
    active_users: int = Field(ge=0)
    blocked_users: int = Field(ge=0)


# Admin Dashboard Response

class AdminDashboardResponse(BaseModel):

    message: str
    name: str
    email: str
    role: str
    metrics: DashboardMetrics


# Registered Users List

class AdminUsersResponse(BaseModel):

    total: int
    offset: int
    limit: int
    users: list[UserResponse]


# Block / Unblock Response

class AdminUserActionResponse(BaseModel):

    message: str
    user: UserResponse


# Delete User Response

class AdminDeleteUserResponse(BaseModel):

    message: str
    user_id: int