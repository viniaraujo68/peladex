from datetime import date

from fastapi import status
from sqlalchemy import delete as sa_delete
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import limits, models, schemas
from .errors import api_error


def _validate_size(body: schemas.MatchdayCreate) -> None:
    if not limits.matchday_date_allowed(body.date, date.today()):
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "date_out_of_range",
            "The date must be between 2000-01-01 and one year from today.",
        )
    if not body.matches:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "matchday_empty",
            "A matchday needs two teams and at least one match.",
        )
    if len(body.matches) > limits.MAX_MATCHDAY_MATCHES:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "too_many_matches",
            f"A matchday takes at most {limits.MAX_MATCHDAY_MATCHES} matches.",
        )
    if sum(len(match.goals) for match in body.matches) > limits.MAX_MATCHDAY_GOALS:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "too_many_matchday_goals",
            f"A matchday takes at most {limits.MAX_MATCHDAY_GOALS} goals.",
        )


def ensure_date_free(
    db: DBSession,
    group_id: int,
    day: date,
    matchday_id: int | None = None,
) -> None:
    taken = db.exec(
        select(models.Matchday.id).where(
            models.Matchday.group_id == group_id,
            models.Matchday.date == day,
            models.Matchday.id != matchday_id,
        )
    ).first()
    if taken is not None:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "matchday_exists",
            f"The group already has a matchday on {day.isoformat()}.",
        )


def validate_payload(db: DBSession, group_id: int, body: schemas.MatchdayCreate) -> None:
    _validate_size(body)
    if body.venue_id is not None:
        venue = db.get(models.Venue, body.venue_id)
        if not venue or venue.group_id != group_id:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "venue_in_other_group",
                "The venue belongs to another group.",
            )

    referenced: set[int] = set()
    for team in body.teams:
        referenced.update(team.player_ids)
    for match in body.matches:
        for goal in match.goals:
            referenced.add(goal.player_id)
            if goal.assist_player_id is not None:
                referenced.add(goal.assist_player_id)
        referenced.update(change.player_id for change in match.lineup_changes)
    if body.mvp_player_id is not None:
        referenced.add(body.mvp_player_id)

    if referenced:
        owned = set(db.exec(
            select(models.Player.id).where(
                models.Player.group_id == group_id, models.Player.id.in_(referenced)
            )
        ).all())
        if owned != referenced:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "player_in_other_group",
                "A player belongs to another group.",
            )

    seen: dict[int, int] = {}
    for index, team in enumerate(body.teams):
        if len(set(team.player_ids)) != len(team.player_ids):
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "duplicate_player",
                f"A player appears twice in team {team.name}.",
            )
        for player_id in team.player_ids:
            if player_id in seen:
                raise api_error(
                    status.HTTP_400_BAD_REQUEST,
                    "player_in_two_teams",
                    "The same player is on two teams of the matchday.",
                )
            seen[player_id] = index
        if team.goalkeeper_id is not None and team.goalkeeper_id not in team.player_ids:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "goalkeeper_not_in_team",
                f"The goalkeeper of team {team.name} is not in its lineup.",
            )

    completers = {
        change.player_id
        for match in body.matches
        for change in match.lineup_changes
        if change.kind != models.LINEUP_OUT
    }
    if (
        body.mvp_player_id is not None
        and body.mvp_player_id not in seen
        and body.mvp_player_id not in completers
    ):
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "mvp_not_playing",
            "The MVP is not on any team of the matchday.",
        )

    names = [team.name.strip().lower() for team in body.teams]
    if len(set(names)) != len(names):
        raise api_error(
            status.HTTP_400_BAD_REQUEST,
            "duplicate_team",
            "Two teams of the matchday have the same name.",
        )

    for match in body.matches:
        if match.home_team_index >= len(body.teams) or match.away_team_index >= len(body.teams):
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "unknown_team",
                "A match points to a team the matchday does not have.",
            )
        if match.home_team_index == match.away_team_index:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "same_team_twice",
                "A team cannot play against itself.",
            )
        if len(match.goals) > match.home_score + match.away_score:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "too_many_goals",
                "A match lists more goals than its score.",
            )
        playing = _validate_lineup_changes(match, seen)
        _validate_goalkeepers(match, body.teams)
        for goal in match.goals:
            if goal.player_id not in playing:
                _refuse_scorer(goal, match, seen)
            if goal.assist_player_id is None:
                continue
            if goal.own_goal:
                raise api_error(
                    status.HTTP_400_BAD_REQUEST,
                    "own_goal_assist",
                    "An own goal cannot have an assist.",
                )
            if goal.assist_player_id == goal.player_id:
                raise api_error(
                    status.HTTP_400_BAD_REQUEST,
                    "self_assist",
                    "A player cannot assist their own goal.",
                )
            if playing.get(goal.assist_player_id) != playing[goal.player_id]:
                raise api_error(
                    status.HTTP_400_BAD_REQUEST,
                    "assist_other_team",
                    "The assist must come from the scorer's team.",
                )


def match_team_indexes(match: schemas.MatchIn, seen: dict[int, int]) -> dict[int, int]:
    sides = (match.home_team_index, match.away_team_index)
    playing = {player_id: index for player_id, index in seen.items() if index in sides}
    for change in match.lineup_changes:
        if change.kind == models.LINEUP_OUT:
            playing.pop(change.player_id, None)
        else:
            playing[change.player_id] = change.team_index
    return playing


def _validate_lineup_changes(match: schemas.MatchIn, seen: dict[int, int]) -> dict[int, int]:
    sides = (match.home_team_index, match.away_team_index)
    changed: set[int] = set()
    for change in match.lineup_changes:
        if change.team_index not in sides:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "lineup_change_off_match",
                "A lineup change points to a team that does not play that match.",
            )
        if change.player_id in changed:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "duplicate_lineup_change",
                "A player has two lineup changes in the same match.",
            )
        changed.add(change.player_id)
        if change.kind == models.LINEUP_OUT and seen.get(change.player_id) != change.team_index:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "left_out_not_in_team",
                "A player marked as out of a match is not on that team.",
            )
        if change.kind == models.LINEUP_IN and seen.get(change.player_id) in sides:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "completer_in_match",
                "A player who completes a team already plays that match.",
            )
        if change.kind == models.LINEUP_GOALKEEPER and seen.get(change.player_id) in sides:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "goalkeeper_in_match",
                "A rotating goalkeeper is in the lineup of one of the teams of that match.",
            )
    return match_team_indexes(match, seen)


def _validate_goalkeepers(match: schemas.MatchIn, teams: list[schemas.TeamIn]) -> None:
    left_out = {
        change.player_id for change in match.lineup_changes if change.kind == models.LINEUP_OUT
    }
    fixed_ids = {team.goalkeeper_id for team in teams if team.goalkeeper_id is not None}
    if any(
        change.kind == models.LINEUP_GOALKEEPER and change.player_id in fixed_ids
        for change in match.lineup_changes
    ):
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "fixed_goalkeeper_elsewhere",
            "A team's fixed goalkeeper cannot keep goal for another team.",
        )
    for team_index in (match.home_team_index, match.away_team_index):
        rotating = [
            change for change in match.lineup_changes
            if change.kind == models.LINEUP_GOALKEEPER and change.team_index == team_index
        ]
        if len(rotating) > 1:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "two_goalkeepers",
                "A team has two goalkeepers in the same match.",
            )
        fixed = teams[team_index].goalkeeper_id
        if rotating and fixed is not None and fixed not in left_out:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "fixed_goalkeeper_plays",
                "A team's fixed goalkeeper plays that match: mark him out to put another "
                "goalkeeper in.",
            )


def _refuse_scorer(goal: schemas.GoalIn, match: schemas.MatchIn, seen: dict[int, int]) -> None:
    if goal.player_id not in seen:
        raise api_error(
            status.HTTP_400_BAD_REQUEST,
            "scorer_not_playing",
            "A scorer is not on any team of the matchday.",
        )
    if seen[goal.player_id] in (match.home_team_index, match.away_team_index):
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "scorer_left_out",
            "A scorer was marked as out of that match.",
        )
    if goal.own_goal:
        raise api_error(
            status.HTTP_400_BAD_REQUEST,
            "own_goal_off_match",
            "An own goal is by someone who does not play that match.",
        )
    raise api_error(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "scorer_team_not_in_match",
        "A scorer's team is not one of the two teams of that match.",
    )


def clear_children(db: DBSession, matchday_id: int) -> None:
    team_ids = select(models.Team.id).where(models.Team.matchday_id == matchday_id)
    match_ids = select(models.Match.id).where(models.Match.matchday_id == matchday_id)
    opts = {"synchronize_session": False}
    db.execute(sa_delete(models.Goal).where(models.Goal.match_id.in_(match_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.LineupChange).where(models.LineupChange.match_id.in_(match_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.Match).where(models.Match.matchday_id == matchday_id),
               execution_options=opts)
    db.execute(sa_delete(models.TeamMember).where(models.TeamMember.team_id.in_(team_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.Team).where(models.Team.matchday_id == matchday_id),
               execution_options=opts)
    db.flush()


def credited_team(scorer_team: int, own_goal: bool, home_id: int, away_id: int) -> int:
    if own_goal and scorer_team == home_id:
        return away_id
    if own_goal and scorer_team == away_id:
        return home_id
    return scorer_team


def apply_payload(db: DBSession, matchday: models.Matchday,
                  body: schemas.MatchdayCreate) -> None:
    matchday.date = body.date
    matchday.venue_id = body.venue_id
    matchday.mvp_player_id = body.mvp_player_id
    matchday.notes = body.notes
    if body.tracking_level is not None:
        matchday.tracking_level = body.tracking_level
    db.add(matchday)
    db.flush()

    team_ids: list[int] = []
    seen: dict[int, int] = {}
    for index, team_in in enumerate(body.teams):
        team = models.Team(matchday_id=matchday.id, name=team_in.name.strip(),
                           color=team_in.color, sort_index=index)
        db.add(team)
        db.flush()
        team_ids.append(team.id)
        for player_id in team_in.player_ids:
            db.add(models.TeamMember(
                team_id=team.id,
                player_id=player_id,
                goalkeeper=player_id == team_in.goalkeeper_id,
            ))
            seen[player_id] = index

    for index, match_in in enumerate(body.matches):
        home_id = team_ids[match_in.home_team_index]
        away_id = team_ids[match_in.away_team_index]
        match = models.Match(
            matchday_id=matchday.id, sort_index=index,
            home_team_id=home_id, away_team_id=away_id,
            home_score=match_in.home_score, away_score=match_in.away_score,
        )
        db.add(match)
        db.flush()
        playing = match_team_indexes(match_in, seen)
        for change_in in match_in.lineup_changes:
            db.add(models.LineupChange(
                match_id=match.id,
                team_id=team_ids[change_in.team_index],
                player_id=change_in.player_id,
                kind=change_in.kind,
            ))
        for goal_in in match_in.goals:
            credited = credited_team(team_ids[playing[goal_in.player_id]], goal_in.own_goal,
                                     home_id, away_id)
            db.add(models.Goal(match_id=match.id, player_id=goal_in.player_id,
                               team_id=credited, own_goal=goal_in.own_goal,
                               assist_player_id=goal_in.assist_player_id))
