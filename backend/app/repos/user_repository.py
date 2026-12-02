from app.extensions import db
from app.models import User
from sqlalchemy import func, select


class UserRepository:
    def get_by_id(self, user_id):
        return db.session.get(User, user_id)

    def get_by_email(self, email):
        return db.session.scalar(
            select(User).where(func.lower(User.email) == email.casefold())
        )

    def add(self, user):
        db.session.add(user)
        return user
