import os
import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader

ROLES = {"engineer", "viewer"}

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class User:
    name: str
    role: str


def load_users() -> dict[str, User]:
    """Read OPSPILOT_API_KEYS="key:name:role,key:name:role" from the environment."""
    users: dict[str, User] = {}
    for item in os.environ.get("OPSPILOT_API_KEYS", "").split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split(":")
        if len(parts) != 3 or parts[2] not in ROLES:
            raise RuntimeError("OPSPILOT_API_KEYS must look like key:name:role (role: engineer or viewer)")
        key, name, role = parts
        users[key] = User(name=name, role=role)
    return users


def current_user(api_key: str | None = Security(api_key_header)) -> User:
    if not api_key:
        raise HTTPException(status_code=401, detail="missing API key")
    found = None
    for key, user in load_users().items():
        if secrets.compare_digest(api_key.encode(), key.encode()):  # constant-time comparison
            found = user
    if found is None:
        raise HTTPException(status_code=401, detail="invalid API key")
    return found


def require_engineer(user: User = Depends(current_user)) -> User:
    if user.role != "engineer":
        raise HTTPException(status_code=403, detail="engineer role required")
    return user