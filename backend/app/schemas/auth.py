from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=12, max_length=1024)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)


class GoogleLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id_token: str = Field(min_length=1)
    password: str | None = Field(default=None, min_length=1, max_length=1024)


class AuthUser(BaseModel):
    id: int
    email: str
    first_name: str | None
    last_name: str | None
    email_verified: bool


class AccessResponse(BaseModel):
    access_token: str


class LoginResponse(AccessResponse):
    user: AuthUser


class ConfigResponse(BaseModel):
    google_client_id: str | None


class MessageResponse(BaseModel):
    message: str


class ErrorResponse(BaseModel):
    error: str
