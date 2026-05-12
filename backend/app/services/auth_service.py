from __future__ import annotations

from datetime import UTC, datetime, timedelta

from jose import JWTError, jwt

from app.core.config import Settings
from app.domain.models import AuthUser
from app.clients.security import hash_password, verify_password
from app.repositories.user_repository import UserRepository


class AuthenticationError(Exception):
    pass


class TokenValidationError(Exception):
    pass


class AuthService:
    def __init__(self, settings: Settings, user_repository: UserRepository) -> None:
        self._settings = settings
        self._users = user_repository

    @property
    def username(self) -> str:
        return self._settings.auth.username

    @property
    def display_name(self) -> str:
        return self._settings.auth.display_name

    def bootstrap_default_user(self) -> AuthUser:
        entity = self._users.ensure_user(
            username=self._settings.auth.username,
            password_hash=hash_password(self._settings.auth.password),
            display_name=self._settings.auth.display_name,
            role="operator",
        )
        return AuthUser(id=entity.id, username=entity.username, display_name=entity.display_name)

    def authenticate(self, username: str, password: str) -> AuthUser | None:
        entity = self._users.get_by_username(username)
        if entity is None or not entity.is_active:
            return None

        if not verify_password(password, entity.password_hash):
            return None

        return AuthUser(id=entity.id, username=entity.username, display_name=entity.display_name)

    def get_user(self, username: str) -> AuthUser | None:
        entity = self._users.get_by_username(username)
        if entity is None:
            return None
        return AuthUser(id=entity.id, username=entity.username, display_name=entity.display_name)

    def create_access_token(self, user: AuthUser) -> tuple[str, int]:
        expires_in = self._settings.auth.access_token_ttl_minutes * 60
        expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)
        payload = {
            "sub": user.username,
            "uid": user.id,
            "type": "access",
            "display_name": user.display_name,
            "exp": expires_at,
        }
        token = jwt.encode(
            payload,
            self._settings.auth.jwt_secret,
            algorithm=self._settings.auth.jwt_algorithm,
        )
        return token, expires_in

    def create_document_token(self, presentation_id: str) -> str:
        expires_at = datetime.now(UTC) + timedelta(
            minutes=self._settings.auth.doc_token_ttl_minutes,
        )
        payload = {
            "sub": self._settings.auth.username,
            "type": "document",
            "presentation_id": presentation_id,
            "exp": expires_at,
        }
        return jwt.encode(
            payload,
            self._settings.auth.jwt_secret,
            algorithm=self._settings.auth.jwt_algorithm,
        )

    def validate_access_token(self, token: str) -> dict[str, str]:
        payload = self._decode(token)
        if payload.get("type") != "access":
            raise TokenValidationError("Неверный тип токена доступа")

        username = str(payload.get("sub") or "")
        display_name = str(payload.get("display_name") or self._settings.auth.display_name)
        user_id = str(payload.get("uid") or "")

        if not username:
            raise TokenValidationError("В токене отсутствует пользователь")

        return {
            "id": user_id,
            "username": username,
            "display_name": display_name,
        }

    def validate_document_token(self, token: str, presentation_id: str) -> None:
        payload = self._decode(token)
        if payload.get("type") != "document":
            raise TokenValidationError("Неверный тип сервисного токена")

        token_presentation_id = str(payload.get("presentation_id") or "")
        if token_presentation_id != presentation_id:
            raise TokenValidationError("Токен не подходит для этой презентации")

    def _decode(self, token: str) -> dict[str, object]:
        try:
            payload = jwt.decode(
                token,
                self._settings.auth.jwt_secret,
                algorithms=[self._settings.auth.jwt_algorithm],
                options={"verify_aud": False},
            )
        except JWTError as exc:
            raise TokenValidationError("Токен недействителен или истек") from exc
        return payload
