from app.extensions import db
from app.models import AuthIdentity, AuthSession
from sqlalchemy import select
from sqlalchemy.orm import joinedload


class AuthRepository:
    def get_identity(self, provider, subject):
        return db.session.scalar(
            select(AuthIdentity)
            .options(joinedload(AuthIdentity.user))
            .where(
                AuthIdentity.provider == provider,
                AuthIdentity.provider_subject == subject,
            )
        )

    def get_password_identity(self, user_id):
        return db.session.scalar(
            select(AuthIdentity).where(
                AuthIdentity.user_id == user_id, AuthIdentity.provider == "password"
            )
        )

    def add_identity(self, identity):
        db.session.add(identity)
        return identity

    def add_session(self, session):
        db.session.add(session)
        return session

    def get_session(self, session_id, *, lock=False):
        return db.session.get(AuthSession, session_id, with_for_update=lock)
