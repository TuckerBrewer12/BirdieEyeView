from typing import List

from api.messages import SCAN_REVIEW_REASONS
from api.scan_schemas import ScanReviewNote
from services.scan_assembly import ScanNote


def review_notes(notes: List[ScanNote], *, name_missing: bool) -> List[ScanReviewNote]:
    about_holes = [
        ScanReviewNote(hole_number=note.hole, field=note.kind.field, message=SCAN_REVIEW_REASONS[note.kind])
        for note in notes
    ]
    about_the_name = [ScanReviewNote(message=SCAN_REVIEW_REASONS["player_name_not_read"])] if name_missing else []
    return about_the_name + about_holes
