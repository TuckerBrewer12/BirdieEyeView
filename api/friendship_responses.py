from typing import List, Optional

from analytics.history_cache import HistoryCache
from analytics.player_figures import PlayerFigures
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


async def friendship_list(
    db: DatabaseManager, histories: HistoryCache, rows: List[dict], viewer: str
) -> List[FriendshipResponse]:
    responses = [friendship_response(row) for row in rows]
    friends = [_other_player(response, viewer) for response in responses if response.status == "accepted"]
    if not friends:
        return responses
    figures = await histories.figures.load(await db.users.get_users_with_stats_versions(friends))
    return [_with_figures(response, figures.get(_other_player(response, viewer))) for response in responses]


def _other_player(friendship: FriendshipResponse, viewer: str) -> str:
    return friendship.addressee_id if friendship.requester_id == viewer else friendship.requester_id


def _with_figures(friendship: FriendshipResponse, figures: Optional[PlayerFigures]) -> FriendshipResponse:
    if friendship.status != "accepted" or figures is None:
        return friendship
    last_played = figures.last_played.isoformat() if figures.last_played is not None else None
    return friendship.model_copy(
        update={"friend_handicap_index": figures.handicap_index, "friend_last_played": last_played}
    )
