
import pytest
from pydantic import ValidationError

from api.request_models import HoleScoreUpdate
from api.routers import rounds


def test_update_round_request_rejects_duplicate_holes():
    with pytest.raises(ValidationError):
        rounds.UpdateRoundRequest(hole_scores=[{"hole_number": 1}, {"hole_number": 1}])


def test_hole_score_update_rejects_putts_above_strokes():
    with pytest.raises(ValidationError):
        HoleScoreUpdate(hole_number=1, strokes=2, putts=3)
