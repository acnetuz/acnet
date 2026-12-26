"""Request bodies. Field validation only; business rules live in the use cases."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class NameIn(BaseModel):
    first: str
    last: str


class ProfileIn(BaseModel):
    display_name: NameIn | None = None
    locale: str | None = None


class VerifyIn(BaseModel):
    provider: str = Field(max_length=32)
    login: str = Field(max_length=256)
    password: str = Field(max_length=256)
    hemis_university: str | None = Field(default=None, max_length=64)


class MailboxIn(BaseModel):
    kind: Literal["personal", "custom"]
    local_part: str | None = None
    message: str | None = None


class RespondIn(BaseModel):
    accept: bool


class DomainIn(BaseModel):
    domain: str
    scope: Literal["personal", "institution"]


class ForwardingIn(BaseModel):
    email: str = Field(max_length=320)


class ForwardingCodeIn(BaseModel):
    code: str = Field(max_length=32)


class AdminSessionIn(BaseModel):
    token: str = Field(max_length=256)


class SlugIn(BaseModel):
    slug: str


class DecideIn(BaseModel):
    approve: bool


class ReassignIn(BaseModel):
    telegram_id: int


class RecipientIn(BaseModel):
    telegram_id: int
    label: str | None = None
