from app.adapters.google_adapter import GoogleAdapter
from app.adapters.password_adapter import PasswordAdapter
from app.repos.auth_repository import AuthRepository
from app.repos.user_repository import UserRepository
from app.schemas.auth import (
    AccessResponse,
    AuthUser,
    ConfigResponse,
    ErrorResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RegisterRequest,
)
from app.services.auth_service import AuthError, AuthService
from app.services.password_reset import request_reset, reset_password
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    get_jwt,
    get_jwt_identity,
    jwt_required,
    set_refresh_cookies,
    unset_refresh_cookies,
)
from pydantic import ValidationError

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _service():
    client_id = current_app.config.get("GOOGLE_CLIENT_ID")
    return AuthService(
        UserRepository(),
        AuthRepository(),
        PasswordAdapter(),
        GoogleAdapter(client_id) if client_id else None,
    )


def _payload(schema_class):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise AuthError("Expected a JSON object", 400)
    try:
        return schema_class.model_validate(body)
    except ValidationError as exc:
        raise AuthError(str(exc.errors(include_input=False)), 422) from exc


def _session_context():
    return {"user_agent": request.user_agent.string, "ip_address": request.remote_addr}


def _token_response(user, access, refresh, status=200):
    response = jsonify(LoginResponse(user=user, access_token=access).model_dump())
    set_refresh_cookies(response, refresh)
    return response, status


@auth_bp.errorhandler(AuthError)
def _auth_error(error):
    return jsonify(ErrorResponse(error=str(error)).model_dump()), error.status_code


@auth_bp.post("/register")
def register():
    return _token_response(
        *_service().register(
            **_payload(RegisterRequest).model_dump(), **_session_context()
        ),
        status=201,
    )


@auth_bp.post("/login")
def login():
    return _token_response(
        *_service().login(**_payload(LoginRequest).model_dump(), **_session_context())
    )


@auth_bp.get("/config")
def config():
    return jsonify(
        ConfigResponse(
            google_client_id=current_app.config.get("GOOGLE_CLIENT_ID") or None
        ).model_dump()
    )


@auth_bp.post("/google")
def google_login():
    return _token_response(
        *_service().login_google(
            **_payload(GoogleLoginRequest).model_dump(), **_session_context()
        )
    )


@auth_bp.post("/refresh")
@jwt_required(refresh=True, locations=["cookies"])
def refresh():
    claims = get_jwt()
    access, token = _service().refresh(
        int(get_jwt_identity()), claims["sid"], claims["jti"]
    )
    response = jsonify(AccessResponse(access_token=access).model_dump())
    set_refresh_cookies(response, token)
    return response


@auth_bp.post("/logout")
@jwt_required(refresh=True, locations=["cookies"])
def logout():
    _service().logout(int(get_jwt_identity()), get_jwt()["sid"])
    response = jsonify(MessageResponse(message="Logged out").model_dump())
    unset_refresh_cookies(response)
    return response


@auth_bp.get("/me")
@jwt_required(locations=["headers"])
def me():
    return jsonify(
        AuthUser.model_validate(
            _service().me(int(get_jwt_identity()), get_jwt()["sid"])
        ).model_dump()
    )


@auth_bp.post("/forgot-password")
def forgot_password():
    request_reset(_payload(ForgotPasswordRequest).email)
    return jsonify(
        MessageResponse(
            message="If this email has a password account, you will receive a reset link."
        ).model_dump()
    )


@auth_bp.post("/reset-password")
def change_forgotten_password():
    payload = _payload(ResetPasswordRequest)
    reset_password(payload.token, payload.password)
    return jsonify(
        MessageResponse(
            message="Password updated. Sign in with your new password."
        ).model_dump()
    )
