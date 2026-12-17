from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import Path, Query
from pydantic import AfterValidator, BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from .parser import (
    MAX_MATCHDAY_TEAMS,
    MAX_NAME_LENGTH,
    MAX_NOTES_LENGTH,
    MAX_TEAM_NAME_LENGTH,
    MAX_TEAM_PLAYERS,
    clean_text,
)

MAX_ID = 2**31 - 1
MAX_SCORE = 99
MAX_PLAYER_POSITIONS = 11
MAX_OUTFIELD_PLAYERS = 10
MIN_BIRTH_DATE = date(1900, 1, 1)
MAX_PASSWORD_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 500
TEAM_COLOR_PATTERN = r"^(#[0-9a-fA-F]{6})?$"

BLANK_NAME = "blank_name"


def required_name(value: str) -> str:
    cleaned = clean_text(value)
    if not cleaned:
        raise PydanticCustomError(BLANK_NAME, "The name is empty.")
    return cleaned


def required_display_name(value: str) -> str:
    return required_name(value).lower()


Name = Annotated[str, Field(max_length=MAX_NAME_LENGTH), AfterValidator(required_name)]
PlayerName = Annotated[
    str,
    Field(max_length=MAX_NAME_LENGTH),
    AfterValidator(required_display_name),
]
TeamName = Annotated[
    str,
    Field(max_length=MAX_TEAM_NAME_LENGTH),
    AfterValidator(required_display_name),
]
Id = Annotated[int, Field(ge=1, le=MAX_ID)]
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]
StandingsOrder = Literal["points", "win_rate"]
PitchLine = Literal["goalkeeper", "defense", "midfield", "attack", "bench"]


class Credentials(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(min_length=6, max_length=MAX_PASSWORD_LENGTH)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class UserOut(BaseModel):
    id: int
    username: str


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(min_length=6, max_length=MAX_PASSWORD_LENGTH)


class GroupCreate(BaseModel):
    name: Name
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    visibility: str = "private"


class GroupUpdate(BaseModel):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    visibility: str | None = None
    win_points: int | None = Field(default=None, ge=0, le=10)
    draw_points: int | None = Field(default=None, ge=0, le=10)
    loss_points: int | None = Field(default=None, ge=0, le=10)
    track_scorers: bool | None = None
    track_assists: bool | None = None
    standings_order: StandingsOrder | None = None
    outfield_players: int | None = Field(default=None, ge=1, le=MAX_OUTFIELD_PLAYERS)
    default_venue_id: Id | None = None


class GroupOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str
    visibility: str
    share_token: str | None
    win_points: int
    draw_points: int
    loss_points: int
    track_scorers: bool = True
    track_assists: bool = False
    standings_order: StandingsOrder = "points"
    outfield_players: int = 7
    default_venue_id: int | None = None
    default_venue_name: str | None = None
    matchday_count: int = 0
    player_count: int = 0


class NamedCreate(BaseModel):
    name: Name


class PlayerCreate(BaseModel):
    name: PlayerName


class NamedOut(BaseModel):
    id: int
    name: str


class PlayerOut(BaseModel):
    id: int
    name: str
    active: bool
    birth_date: date | None = None
    age: int | None = None
    positions: list[str] = []
    photo_version: str | None = None


class PositionOut(BaseModel):
    code: str
    line: str


class PlayerUpdate(BaseModel):
    name: PlayerName | None = None
    active: bool | None = None
    birth_date: date | None = None
    positions: list[str] | None = Field(default=None, max_length=MAX_PLAYER_POSITIONS)

    @field_validator("birth_date")
    @classmethod
    def plausible_birth_date(cls, value: date | None) -> date | None:
        if value is not None and not (MIN_BIRTH_DATE <= value <= date.today()):
            raise ValueError("birth date out of range")
        return value

    @field_validator("positions")
    @classmethod
    def distinct_positions(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("positions must not repeat")
        return value


class GoalIn(BaseModel):
    player_id: Id
    own_goal: bool = False
    assist_player_id: Id | None = None


LineupChangeKind = Literal["in", "out"]


class LineupChangeIn(BaseModel):
    team_index: int = Field(ge=0)
    player_id: Id
    kind: LineupChangeKind


class MatchIn(BaseModel):
    home_team_index: int = Field(ge=0)
    away_team_index: int = Field(ge=0)
    home_score: int = Field(default=0, ge=0, le=MAX_SCORE)
    away_score: int = Field(default=0, ge=0, le=MAX_SCORE)
    goals: list[GoalIn] = Field(default=[], max_length=2 * MAX_SCORE)
    lineup_changes: list[LineupChangeIn] = Field(default=[], max_length=2 * MAX_TEAM_PLAYERS)


class TeamIn(BaseModel):
    name: TeamName
    color: str = Field(default="", pattern=TEAM_COLOR_PATTERN)
    player_ids: list[Id] = Field(default=[], max_length=MAX_TEAM_PLAYERS)


class MatchdayCreate(BaseModel):
    date: date
    venue_id: Id | None = None
    mvp_player_id: Id | None = None
    notes: str = Field(default="", max_length=MAX_NOTES_LENGTH)
    teams: list[TeamIn] = Field(default=[], max_length=MAX_MATCHDAY_TEAMS)
    matches: list[MatchIn] = []


class GoalOut(BaseModel):
    id: int
    player_id: int
    player_name: str
    team_id: int
    own_goal: bool
    assist_player_id: int | None = None
    assist_name: str | None = None


class LineupChangeOut(BaseModel):
    team_id: int
    player_id: int
    player_name: str
    kind: LineupChangeKind


class MatchOut(BaseModel):
    id: int
    sort_index: int
    home_team_id: int
    home_team_name: str
    away_team_id: int
    away_team_name: str
    home_score: int
    away_score: int
    goals: list[GoalOut]
    lineup_changes: list[LineupChangeOut] = []


class TeamMemberOut(BaseModel):
    player_id: int
    name: str
    line: PitchLine
    position: str | None = None
    photo_version: str | None = None


class TeamStandingOut(BaseModel):
    team_id: int
    name: str
    color: str
    played: int
    wins: int
    draws: int
    losses: int
    goals_for: int
    goals_against: int
    goal_diff: int
    points: int
    win_rate: float
    members: list[TeamMemberOut]


class ScorerOut(BaseModel):
    player_id: int
    name: str
    goals: int


class AssisterOut(BaseModel):
    player_id: int
    name: str
    assists: int


MatchdayType = Literal["winner_stays_on", "single", "all"]
MinMatchdays = Annotated[int, Query(ge=1, le=50)]


@dataclass(frozen=True)
class Period:
    date_from: date | None = None
    date_to: date | None = None
    matchday_type: MatchdayType | None = None


class MatchdayTypesOut(BaseModel):
    matchday_type: MatchdayType
    winner_stays_on_matchdays: int
    single_match_matchdays: int


class MatchdayOut(BaseModel):
    id: int
    date: date
    venue_id: int | None
    venue_name: str | None
    mvp_player_id: int | None
    mvp_name: str | None
    notes: str
    standings: list[TeamStandingOut]
    matches: list[MatchOut]
    champion_team_id: int | None
    top_scorers: list[ScorerOut]
    top_assisters: list[AssisterOut]
    total_goals: int
    total_assists: int
    goal_mismatch: bool
    single_match: bool


class FormEntry(BaseModel):
    date: date
    position: int
    teams: int
    champion: bool


class PlayerRow(BaseModel):
    player_id: int
    name: str
    matchdays: int
    matches: int
    wins: int
    draws: int
    losses: int
    points: int
    win_rate: float
    goals: int
    own_goals: int
    own_goals_per_match: float
    own_goals_per_matchday: float
    assists: int
    contributions: int
    goals_per_matchday: float
    assists_per_matchday: float
    contributions_per_matchday: float
    goals_per_match: float
    assists_per_match: float
    contributions_per_match: float
    team_goals: int
    team_goals_per_match: float
    team_goals_per_matchday: float
    goals_conceded: int
    goals_conceded_per_match: float
    goals_conceded_per_matchday: float
    goal_difference: int
    goal_difference_per_match: float
    goal_difference_per_matchday: float
    goal_share: float | None
    assist_share: float | None
    contribution_share: float | None
    mvp_count: int
    top_scorer_matchdays: int
    top_assister_matchdays: int
    top_contributor_matchdays: int
    titles: int
    title_rate: float
    presence: float
    qualified: bool
    recent_win_rate: float | None
    title_streak: int
    best_title_streak: int
    matches_per_matchday: float
    recent_form: list[FormEntry]
    goal_streak: int
    goal_drought: int
    best_clean_sheet_streak: int
    presence_streak: int
    absent_matchdays: int
    rank: int | None = None
    previous_rank: int | None = None


class StatsOut(BaseModel):
    matchday_types: MatchdayTypesOut
    ranking: list[PlayerRow]
    previous_ranking: list[PlayerRow]
    total_matchdays: int
    min_qualifying_matchdays: int
    total_matches: int
    total_goals: int
    total_assists: int
    draw_rate: float
    first_date: date | None = None
    last_date: date | None = None


class TimelinePoint(BaseModel):
    date: date
    matches: int
    goals: int
    assists: int
    goals_per_match: float
    players: int
    single_match: bool


class ScorelineRow(BaseModel):
    label: str
    count: int
    share: float


class TimelineOut(BaseModel):
    points: list[TimelinePoint]
    scorelines: list[ScorelineRow]
    goals_per_match: float
    goals_per_matchday: float
    assists_per_matchday: float


class AssistLink(BaseModel):
    assist_player_id: int
    assist_name: str
    scorer_player_id: int
    scorer_name: str
    goals: int


class PairLeaderRow(BaseModel):
    player_a_id: int
    player_a: str
    player_b_id: int
    player_b: str
    matchdays: int
    win_rate: float
    expected: float
    delta: float
    assists_a_to_b: int
    assists_b_to_a: int


class PairLeaderboard(BaseModel):
    together: list[PairLeaderRow]
    apart: list[PairLeaderRow]
    assists: list[AssistLink]
    min_matchdays: int
    by_matchdays: list[int]


class RivalryRow(BaseModel):
    leader_id: int
    leader: str
    trailer_id: int
    trailer: str
    matchdays: int
    matches: int
    wins: int
    draws: int
    losses: int
    win_rate: float


class RivalryBoard(BaseModel):
    lopsided: list[RivalryRow]
    classics: list[RivalryRow]
    balanced: list[RivalryRow]
    min_matchdays: int
    by_matchdays: list[int]


class ComboIn(BaseModel):
    together: list[Id] = Field(default_factory=list, max_length=8)
    against: list[Id] = Field(default_factory=list, max_length=8)
    date_from: date | None = None
    date_to: date | None = None
    matchday_type: MatchdayType | None = None


class ComboOut(BaseModel):
    matchdays: int
    matches: int
    wins: int
    draws: int
    losses: int
    points: int
    goals_for: int
    goals_against: int
    win_rate: float
    dates: list[date]
    players: list[PlayerRow]
    assist_links: list[AssistLink]


class EvolutionPoint(BaseModel):
    date: date
    win_rate: float | None
    points: int | None
    goals: int | None = None
    assists: int | None = None
    matches: int | None = None
    matchdays: int | None = None


class EvolutionSeries(BaseModel):
    player_id: int
    name: str
    points: list[EvolutionPoint]


class EvolutionOut(BaseModel):
    dates: list[date]
    series: list[EvolutionSeries]


class PairRow(BaseModel):
    player_id: int
    name: str
    matchdays: int
    win_rate: float
    matchdays_without: int
    win_rate_without: float | None
    delta: float | None


class PlayerMatchdayRow(BaseModel):
    matchday_id: int
    date: date
    team_name: str
    position: int
    teams: int
    played: int
    wins: int
    draws: int
    losses: int
    win_rate: float
    goals: int
    assists: int
    champion: bool
    mvp: bool
    single_match: bool


class PlayerDetailOut(BaseModel):
    player_id: int
    name: str
    age: int | None = None
    positions: list[str] = []
    photo_version: str | None = None
    matchday_types: MatchdayTypesOut
    summary: PlayerRow
    history: list[PlayerMatchdayRow]
    partners: list[PairRow]
    opponents: list[PairRow]
    min_matchdays: int
    partners_by_matchdays: list[int]
    opponents_by_matchdays: list[int]


class ImportIssueOut(BaseModel):
    line: int
    severity: str
    code: str
    message: str
    text: str = ""
    params: dict[str, str | int] = {}


class ImportGoalPreview(BaseModel):
    player: str
    team: str
    own_goal: bool
    assist: str | None = None


class ImportLineupChangePreview(BaseModel):
    team: str
    player: str
    kind: LineupChangeKind


class ImportMatchPreview(BaseModel):
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    goals: list[ImportGoalPreview]
    lineup_changes: list[ImportLineupChangePreview] = []


class ImportTeamPreview(BaseModel):
    name: str
    players: list[str]


class ImportMatchdayPreview(BaseModel):
    date: date | None
    venue: str | None
    mvp: str | None
    notes: str
    teams: list[ImportTeamPreview]
    matches: list[ImportMatchPreview]
    already_exists: bool
    standings: list[dict] = []
    card: MatchdayOut | None = None


class ImportPreviewIn(BaseModel):
    text: str = Field(max_length=200_000)


class ImportPreviewOut(BaseModel):
    ok: bool
    matchdays: list[ImportMatchdayPreview]
    issues: list[ImportIssueOut]
    new_players: list[str]


class ImportCommitIn(BaseModel):
    text: str = Field(max_length=200_000)
    create_missing_players: bool = True


class ImportCommitOut(BaseModel):
    created_matchday_ids: list[int]
    created_players: list[str]
    issues: list[ImportIssueOut]


class PublicGroupOut(BaseModel):
    name: str
    slug: str
    description: str
    track_scorers: bool = True
    track_assists: bool = False
    stats: StatsOut
    evolution: EvolutionOut
    matchdays: list[MatchdayOut]


class PublicStatsOut(BaseModel):
    stats: StatsOut
    evolution: EvolutionOut


class OAuthConsentOut(BaseModel):
    client_name: str
    redirect_host: str


class OAuthRedirectOut(BaseModel):
    redirect_to: str


class OAuthGrantOut(BaseModel):
    id: int
    client_name: str
    created_at: datetime
