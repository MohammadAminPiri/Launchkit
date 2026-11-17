"""Request and response bodies. Inputs end in `In`, outputs in `Out`."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models import Role

# Shape check only; real proof of ownership is the verification email.
# Lowercased here so every lookup and the unique index agree.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]
# The upper bound keeps argon2 from being fed megabytes.
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
# No control characters: the name is used in an email subject line, where a line
# break would be a header injection attempt (and makes the send fail).
OrgName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class RegisterIn(BaseModel):
    email: Email
    password: Password
    org_name: OrgName | None = None


class LoginIn(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(max_length=128)]


class EmailIn(BaseModel):
    email: Email


class TokenIn(BaseModel):
    token: str


class ResetPasswordIn(BaseModel):
    token: str
    password: Password


class PasswordIn(BaseModel):
    password: Annotated[str, StringConstraints(max_length=128)]


class MembershipOut(BaseModel):
    org_id: uuid.UUID
    name: str
    slug: str
    role: str
    plan: str


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    memberships: list[MembershipOut]


class OrgOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # built straight from the ORM object

    id: uuid.UUID
    name: str
    slug: str
    plan: str
    subscription_status: str | None
    current_period_end: datetime | None
    cancel_at_period_end: bool


class OrgUpdateIn(BaseModel):
    name: OrgName


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: Role


class RoleIn(BaseModel):
    role: Role


class InviteIn(BaseModel):
    email: Email
    role: Role = Role.member


class InviteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: Role
    expires_at: datetime


class InviteAcceptedOut(BaseModel):
    org_id: uuid.UUID


class UrlOut(BaseModel):
    url: str
