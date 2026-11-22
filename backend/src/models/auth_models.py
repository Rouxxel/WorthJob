"""
#############################################################################
### Authentication models file
###
### @file auth_models.py
### @author WorthJob team
### @date 2026
#############################################################################

Request and response bodies for POST /auth/register and POST /auth/login.
"""

# Third-party imports
from pydantic import BaseModel, Field

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.user_models import UserCreate, UserResponse

_PASSWORD_MAX = config_loader["auth"]["password_max_length"]


class RegisterRequest(UserCreate):
    """Body of POST /auth/register."""


class LoginRequest(BaseModel):
    """Body of POST /auth/login."""

    email: str = Field(..., min_length=3, max_length=254, description="Registered email address.")
    password: str = Field(..., min_length=1, max_length=_PASSWORD_MAX, description="Password.")


class TokenResponse(BaseModel):
    """Access token issued after registration or login."""

    access_token: str = Field(..., description="JWT to send as `Authorization: Bearer <token>`.")
    token_type: str = Field(default="bearer", description='Always "bearer".')
    expires_in: int = Field(..., description="Token lifetime in seconds.")
    user: UserResponse = Field(..., description="The signed-in user.")
