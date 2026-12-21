from typing import List, Optional

from analytics.history_cache import HistoryCache
from api.user_schemas import FriendshipResponse
from database.db_manager import DatabaseManager


def friendship_response(row: dict) -> FriendshipResponse:
    return FriendshipResponse(
        id=str(row["id"]),
        requester_id=str(row["requester_id"]),
        addressee_id=str(row["addressee_id"]),
        status=row["status"],
        created_at=row["created_at"].isoformat() if row.get("created_at") else "",
        updated_at=row["updated_at"].isoformat() if row.get("updated_at") else "",
        requester_name=row.get("requester_name"),
        addressee_name=row.get("addressee_name"),
    )


async def _friend_figures(
    db: DatabaseManager, histories: HistoryCache, friend_id: str
) -> tuple[Optional[float], Optional[str]]:
    friend = await db.users.get_user(friend_id)
    if friend is None:
        return None, None
    history = await histories.load(friend)
    newest = history.newest_first[0] if history.newest_first else None
    last = newest.date if newest is not None else None
    return history.handicap_index, last.date().isoformat() if last else None


async def friendship_list(
    db: DatabaseManager, histories: HistoryCache, rows: List[dict], viewer: str
) -> List[FriendshipResponse]:
    responses = []
    for row in rows:
        response = friendship_response(row)
        if response.status == "accepted":
            friend_id = response.addressee_id if response.requester_id == viewer else response.requester_id
            index, last_played = await _friend_figures(db, histories, friend_id)
            response = response.model_copy(
                update={"friend_handicap_index": index, "friend_last_played": last_played}
            )
        responses.append(response)
    return responses
