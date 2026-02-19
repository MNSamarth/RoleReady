from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.core.supabase import get_service_role_client


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    return auth_header[7:]


async def get_current_user(request: Request) -> AuthenticatedUser:
    """FastAPI dependency: validates JWT via Supabase Auth and returns the authenticated user."""
    token = _extract_bearer_token(request)
    client = get_service_role_client()
    try:
        response = client.auth.get_user(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    if not response.user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return AuthenticatedUser(user_id=response.user.id)


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


async def check_member_of_organization(user_id: str, org_id: str) -> None:
    """Raise 403 if user is not a member of the organization."""
    client = get_service_role_client()
    resp = (
        client.table("organization_member")
        .select("id")
        .eq("user_id", user_id)
        .eq("organization_id", org_id)
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=403, detail="Not a member of this organization")


async def check_admin_for_organization(user_id: str, org_id: str) -> None:
    """Raise 403 if user is not an admin of the organization."""
    client = get_service_role_client()
    resp = (
        client.table("organization_member")
        .select("id")
        .eq("user_id", user_id)
        .eq("organization_id", org_id)
        .eq("role", "admin")
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=403, detail="Admin role required")


async def get_project_organization_id(project_id: str) -> str:
    """Resolve project_id → organization_id. Raises 404 if not found."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("project")
        .select("organization_id")
        .eq("id", project_id)
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    return resp.data[0]["organization_id"]
