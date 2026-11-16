from fastapi import APIRouter, Depends

from app.deps import get_current_user
from app.models import User
from app.schemas import MembershipOut, MeOut

router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
def read_me(user: User = Depends(get_current_user)) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        memberships=[
            MembershipOut(
                org_id=m.organization_id,
                name=m.organization.name,
                slug=m.organization.slug,
                role=m.role,
                plan=m.organization.plan,
            )
            for m in user.memberships
        ],
    )
