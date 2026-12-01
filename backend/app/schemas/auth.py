from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

SAMPLE_EMAIL = "sampleuser@example.com"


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

    @field_validator("email", mode="before")
    @classmethod
    def resolve_sample_username(cls, value):
        if isinstance(value, str) and value.strip().casefold() == "sampleuser":
            return SAMPLE_EMAIL
        return value


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=12, max_length=1024)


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


class HealthResponse(BaseModel):
    status: str
    service: str
