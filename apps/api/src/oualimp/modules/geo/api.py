from fastapi import APIRouter, Depends, Response

from oualimp.modules.geo.data import Wilaya, wilayas
from oualimp.modules.identity import CurrentUser, get_current_user

router = APIRouter(prefix="/geo", tags=["geo"])


@router.get("/wilayas")
def list_wilayas(response: Response, _: CurrentUser = Depends(get_current_user)) -> list[Wilaya]:
    """The whole division, for the destination picker. It changes only with a new release, so clients cache it."""
    response.headers["Cache-Control"] = "private, max-age=86400"
    return list(wilayas())
