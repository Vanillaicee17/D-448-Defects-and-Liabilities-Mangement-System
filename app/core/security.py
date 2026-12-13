"""Password hashing.

Uses the `bcrypt` library directly: passlib is unmaintained and breaks with bcrypt>=4.1.
"""
import bcrypt

_BCRYPT_ROUNDS = 12
BCRYPT_MAX_BYTES = 72


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(_BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        # Malformed hash or over-long password: treat as a failed match.
        return False


# Used to spend the same bcrypt time when the email does not exist,
# so login response timing does not reveal which emails are registered.
DUMMY_PASSWORD_HASH = hash_password("timing-equaliser-not-a-real-password")
