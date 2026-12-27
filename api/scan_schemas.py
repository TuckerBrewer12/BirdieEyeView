from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from api.schemas import ResponseModel
from services.scan_assembly import ConfidenceLevel, ScanNoteField


class ScannedHole(ResponseModel):
    number: int
    par: Optional[int] = None
    handicap: Optional[int] = None


class ScannedTee(ResponseModel):
    color: Optional[str] = None
    slope_rating: Optional[float] = None
    course_rating: Optional[float] = None
    hole_yardages: Dict[str, int] = Field(default_factory=dict)
    course_handicap: Optional[int] = None


class ScannedCourse(ResponseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    par: Optional[int] = None
    total_holes: Optional[Literal[9, 18]] = None
    holes: List[ScannedHole] = Field(default_factory=list)
    tees: List[ScannedTee] = Field(default_factory=list)


class ScannedHoleScore(ResponseModel):
    hole_number: int
    strokes: Optional[int] = None
    putts: Optional[int] = None
    shots_to_green: Optional[int] = None
    fairway_hit: Optional[bool] = None
    green_in_regulation: Optional[bool] = None
    calculated: List[ScanNoteField] = Field(default_factory=list)


class ScannedRound(ResponseModel):
    course: Optional[ScannedCourse] = None
    tee_box: Optional[str] = None
    date: Optional[str] = None
    hole_scores: List[ScannedHoleScore] = Field(default_factory=list)
    notes: Optional[str] = None


class FieldConfidence(ResponseModel):
    final_confidence: float
    level: ConfidenceLevel
    validation_flags: List[str] = Field(default_factory=list)


class HoleFieldConfidence(ResponseModel):
    strokes: Optional[FieldConfidence] = None
    putts: Optional[FieldConfidence] = None
    green_in_regulation: Optional[FieldConfidence] = None


class HoleConfidence(ResponseModel):
    hole_number: int
    fields: HoleFieldConfidence
    overall: float
    level: ConfidenceLevel


class ScanConfidence(ResponseModel):
    overall: float
    level: ConfidenceLevel
    hole_scores: List[HoleConfidence] = Field(default_factory=list)


class ScanReviewNote(ResponseModel):
    hole_number: Optional[int] = None
    field: Optional[ScanNoteField] = None
    message: str


class ScanResponse(ResponseModel):
    round: ScannedRound
    confidence: ScanConfidence
    fields_needing_review: List[str] = Field(default_factory=list)
    review_notes: List[ScanReviewNote] = Field(default_factory=list)


class ScanPlayerHole(BaseModel):
    hole_number: int
    strokes: Optional[int]


class ScanPlayerOption(BaseModel):
    player: int
    hole_scores: List[ScanPlayerHole]


class ScanPlayerChoiceError(BaseModel):
    detail: str
    code: Literal["choose_player"]
    players: List[ScanPlayerOption]


class OcrTextResponse(ResponseModel):
    ocr_text: str


class SaveScanResponse(ResponseModel):
    id: str
    total_score: Optional[int] = None
