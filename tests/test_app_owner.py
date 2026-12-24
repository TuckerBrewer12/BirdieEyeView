import pytest
from fastapi import HTTPException

from api.dependencies import get_app_owner, is_app_owner_email
from models import User


def golfer(email: str, *, verified: bool = True) -> User:
    return User(name="Golfer", email=email, email_verified=verified)


def test_nobody_owns_the_app_until_the_list_is_set(monkeypatch):
    monkeypatch.delenv("APP_OWNER_EMAILS", raising=False)
    assert not is_app_owner_email("owner@example.com")
    assert not is_app_owner_email("")
    assert not is_app_owner_email(None)


def test_owner_emails_ignore_case_and_spacing(monkeypatch):
    monkeypatch.setenv("APP_OWNER_EMAILS", " Owner@Example.com , second@example.com,")
    assert is_app_owner_email("owner@example.com")
    assert is_app_owner_email("SECOND@example.com")
    assert not is_app_owner_email("third@example.com")


@pytest.mark.asyncio
async def test_only_a_verified_owner_gets_past_the_guard(monkeypatch):
    monkeypatch.setenv("APP_OWNER_EMAILS", "owner@example.com")
    owner = golfer("owner@example.com")
    assert await get_app_owner(owner) is owner
    for refused in (golfer("someone@example.com"), golfer("owner@example.com", verified=False)):
        with pytest.raises(HTTPException) as error:
            await get_app_owner(refused)
        assert error.value.status_code == 403
