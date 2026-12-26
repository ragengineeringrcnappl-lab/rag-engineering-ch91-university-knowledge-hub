import pytest

from app.security.tokens import TokenError, issue_token, verify_token

SECRET = "test-identity-secret-0123456789abcdef"


def test_round_trip_returns_claims():
    token = issue_token({"sub": "stu-amara", "roles": ["student"]}, SECRET, 60, now=1000)
    claims = verify_token(token, SECRET, now=1010)
    assert claims["sub"] == "stu-amara"
    assert claims["roles"] == ["student"]


def test_tampered_payload_is_rejected():
    token = issue_token({"sub": "stu-amara", "roles": ["student"]}, SECRET, 60, now=1000)
    payload, signature = token.split(".")
    forged_payload = payload[:-2] + ("AA" if payload[-2:] != "AA" else "BB")
    with pytest.raises(TokenError, match="bad signature"):
        verify_token(f"{forged_payload}.{signature}", SECRET, now=1010)


def test_wrong_secret_is_rejected():
    token = issue_token({"sub": "stu-amara"}, SECRET, 60, now=1000)
    with pytest.raises(TokenError, match="bad signature"):
        verify_token(token, "another-secret-entirely-0123456789", now=1010)


def test_expired_token_is_rejected_at_boundary():
    token = issue_token({"sub": "stu-amara"}, SECRET, 60, now=1000)
    verify_token(token, SECRET, now=1059)
    with pytest.raises(TokenError, match="expired"):
        verify_token(token, SECRET, now=1060)


@pytest.mark.parametrize("junk", ["", "not-a-token", "a.b.c", "!!.!!"])
def test_malformed_tokens_are_rejected(junk):
    with pytest.raises(TokenError):
        verify_token(junk, SECRET, now=1000)
