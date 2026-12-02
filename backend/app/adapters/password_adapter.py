from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class PasswordAdapter:
    def __init__(self):
        self._hasher = PasswordHasher()

    def hash(self, password):
        return self._hasher.hash(password)

    def verify(self, stored_hash, password):
        try:
            return self._hasher.verify(stored_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, stored_hash):
        return self._hasher.check_needs_rehash(stored_hash)
