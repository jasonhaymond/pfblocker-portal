import time

from app.security import _totp_at, generate_totp_secret, hash_password, verify_password, verify_totp


def test_password_hash_round_trip():
    digest = hash_password("a-long-and-responsible-password")
    assert verify_password(digest, "a-long-and-responsible-password")
    assert not verify_password(digest, "wrong-password")


def test_totp_round_trip():
    secret = generate_totp_secret()
    code = _totp_at(secret, int(time.time()))
    assert verify_totp(secret, code)
