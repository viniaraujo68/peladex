from datetime import date, datetime, timezone

from sqlalchemy import Column, LargeBinary
from sqlmodel import Field, Relationship, SQLModel, UniqueConstraint


TRACKING_SCORE = "score"
TRACKING_SCORERS = "scorers"
TRACKING_ASSISTS = "assists"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True)
    password_hash: str
    created_at: datetime = Field(default_factory=utcnow)


class UserSession(SQLModel, table=True):
    __tablename__ = "session"

    token_hash: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    expires_at: datetime
    created_at: datetime = Field(default_factory=utcnow)


class OAuthClient(SQLModel, table=True):
    __tablename__ = "oauth_client"

    client_id: str = Field(primary_key=True)
    info: str
    created_at: datetime = Field(default_factory=utcnow)
    last_used_at: datetime = Field(default_factory=utcnow)


class OAuthAuthorization(SQLModel, table=True):
    __tablename__ = "oauth_authorization"

    request_hash: str = Field(primary_key=True)
    client_id: str = Field(foreign_key="oauth_client.client_id", index=True)
    params: str
    code_hash: str | None = Field(default=None, unique=True)
    user_id: int | None = Field(default=None, foreign_key="user.id")
    expires_at: datetime


class OAuthGrant(SQLModel, table=True):
    __tablename__ = "oauth_grant"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    client_id: str = Field(foreign_key="oauth_client.client_id", index=True)
    scopes: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class OAuthToken(SQLModel, table=True):
    __tablename__ = "oauth_token"

    token_hash: str = Field(primary_key=True)
    grant_id: int = Field(foreign_key="oauth_grant.id", index=True)
    kind: str
    expires_at: datetime
    rotated_at: datetime | None = None


class Group(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    name: str
    slug: str = Field(unique=True, index=True)
    description: str = ""
    visibility: str = "private"
    share_token: str | None = Field(default=None, index=True)
    win_points: int = 3
    draw_points: int = 1
    loss_points: int = 0
    default_tracking_level: str = TRACKING_SCORERS
    standings_order: str = "points"
    outfield_players: int = 7
    default_venue_id: int | None = Field(default=None, foreign_key="venue.id")
    created_at: datetime = Field(default_factory=utcnow)

    players: list["Player"] = Relationship(back_populates="group")
    venues: list["Venue"] = Relationship(
        back_populates="group",
        sa_relationship_kwargs={"foreign_keys": "Venue.group_id"},
    )
    matchdays: list["Matchday"] = Relationship(back_populates="group")

    def readable_with(self, token: str | None) -> bool:
        return self.visibility == "public" or bool(self.share_token and token == self.share_token)


class Player(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("group_id", "name", name="uq_player_group_name"),)
    id: int | None = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    name: str
    active: bool = True
    birth_date: date | None = None
    created_at: datetime = Field(default_factory=utcnow)

    group: Group | None = Relationship(back_populates="players")


class Position(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(unique=True)
    line: str
    sort_index: int


class PlayerPosition(SQLModel, table=True):
    __tablename__ = "player_position"
    __table_args__ = (UniqueConstraint("player_id", "rank", name="uq_player_position_rank"),)
    player_id: int = Field(foreign_key="player.id", primary_key=True)
    position_id: int = Field(foreign_key="position.id", primary_key=True)
    rank: int


class PlayerPhoto(SQLModel, table=True):
    __tablename__ = "player_photo"
    player_id: int = Field(foreign_key="player.id", primary_key=True)
    content: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    content_type: str
    updated_at: datetime = Field(default_factory=utcnow)


class Venue(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("group_id", "name", name="uq_venue_group_name"),)
    id: int | None = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    name: str

    group: Group | None = Relationship(
        back_populates="venues",
        sa_relationship_kwargs={"foreign_keys": "Venue.group_id"},
    )


class Matchday(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    date: date
    venue_id: int | None = Field(default=None, foreign_key="venue.id")
    mvp_player_id: int | None = Field(default=None, foreign_key="player.id")
    notes: str = ""
    tracking_level: str = TRACKING_SCORERS
    created_at: datetime = Field(default_factory=utcnow)

    group: Group | None = Relationship(back_populates="matchdays")
    teams: list["Team"] = Relationship(
        back_populates="matchday",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )
    matches: list["Match"] = Relationship(
        back_populates="matchday",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )

    @property
    def covers_scorers(self) -> bool:
        return self.tracking_level != TRACKING_SCORE

    @property
    def covers_assists(self) -> bool:
        return self.tracking_level == TRACKING_ASSISTS


class Team(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    matchday_id: int = Field(foreign_key="matchday.id", index=True)
    name: str
    color: str = ""
    sort_index: int = 0

    matchday: Matchday | None = Relationship(back_populates="teams")
    members: list["TeamMember"] = Relationship(
        back_populates="team",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class TeamMember(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    team_id: int = Field(foreign_key="team.id", index=True)
    player_id: int = Field(foreign_key="player.id", index=True)
    goalkeeper: bool = False

    team: Team | None = Relationship(back_populates="members")


class Match(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    matchday_id: int = Field(foreign_key="matchday.id", index=True)
    sort_index: int = 0
    home_team_id: int = Field(foreign_key="team.id", index=True)
    away_team_id: int = Field(foreign_key="team.id", index=True)
    home_score: int = 0
    away_score: int = 0

    matchday: Matchday | None = Relationship(back_populates="matches")
    goals: list["Goal"] = Relationship(
        back_populates="match",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )
    lineup_changes: list["LineupChange"] = Relationship(
        back_populates="match",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


LINEUP_IN = "in"
LINEUP_OUT = "out"
LINEUP_GOALKEEPER = "goalkeeper"


class LineupChange(SQLModel, table=True):
    __tablename__ = "lineup_change"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", name="uq_lineup_change_match_player"),
    )
    id: int | None = Field(default=None, primary_key=True)
    match_id: int = Field(foreign_key="match.id", index=True)
    team_id: int = Field(foreign_key="team.id", index=True)
    player_id: int = Field(foreign_key="player.id", index=True)
    kind: str

    match: Match | None = Relationship(back_populates="lineup_changes")


class Goal(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    match_id: int = Field(foreign_key="match.id", index=True)
    player_id: int = Field(foreign_key="player.id", index=True)
    team_id: int = Field(foreign_key="team.id", index=True)
    own_goal: bool = False
    assist_player_id: int | None = Field(default=None, foreign_key="player.id", index=True)

    match: Match | None = Relationship(back_populates="goals")
