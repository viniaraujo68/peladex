from collections.abc import Callable
from datetime import date
from typing import Annotated, Any

import pydantic_core
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlmodel import Session as DBSession

from .. import models, pairs, schemas
from ..db import engine
from . import reads

SERVER_VERSION = "1.0.0"
INSTRUCTIONS = """\
Peladex keeps the history of a casual football group: its matchdays (each one a "pelada"), \
the teams of each day, the matches between them, the scorers and the day's MVP. Teams exist \
for one day only, so every player number is the record of the teams that player was on.

The site is in Portuguese. Answer with the words its users see: group = "grupo", matchday = \
"pelada", winner_stays_on = "rei da mesa", single = "jogo único", win_rate = "aproveitamento", \
presence = "presença", titles = "títulos", MVP = "craque da pelada", connected assistants = \
"Apps conectados".

How to read the numbers:
- win_rate goes from 0 to 1: points won over points possible. Report it as a percentage. It is \
null when the player had no match in the period: say there is no data, not 0%.
- Winner-stays-on matchdays (several short matches) and single-match matchdays (one long \
match) are never mixed unless asked. matchday_type defaults to "winner_stays_on" when the \
period asked has such matchdays. "all" compares matches of different sizes: say so whenever \
you use it.
- The score is the source of truth. Each matchday has a tracking_level that says what it \
counts for: "score" (results only), "scorers" (results and goals) or "assists" (results, goals \
and assists). Goal numbers count only the scorers and assists matchdays, assist numbers only \
the assists matchdays. Next to a player's numbers, scorer_matchdays and assist_matchdays say \
how many of his matchdays back each one; coverage says the same for the whole period. A goal \
or assist field that is missing means no matchday covered it: say there is no data, not zero. \
Even on a matchday that covers them, scorer and assist counts may be incomplete: a goal can be \
recorded without its scorer, or without who set it up. group_summary tells how many matchdays \
the group has at each level.
- Pair and rivalry numbers add up the matches of every matchday the two players shared. \
Pairs with fewer than min_matchdays matchdays are left out on purpose, so never conclude \
anything from one or two.
- Goalkeeping numbers (a player's goalkeeping, the goalkeepers tool) count only the matches \
the player was recorded in goal: as his team's fixed goalkeeper, or as the rotating goalkeeper \
of that match. Days recorded without goalkeepers count for nobody. Its win_rate and \
clean_sheet_rate go from 0 to 1 like win_rate. Say how many matches in goal back each number: \
there is no minimum, and a few matches say little. In Portuguese: in goal = "no gol", goals \
conceded = "gols sofridos", clean sheet = "jogo sem sofrer gol".
- In the ranking, qualified=false marks players with too few matchdays to be ranked: mention \
them apart. Counters that are zero (titles, mvp_count, own_goals) are left out of each row.
- A period with date_from after date_to, or outside the group's matchdays, is an error that \
says which dates the group has: fix the dates instead of reporting an empty result.
"""


def dumps(data: dict[str, Any]) -> str:
    return pydantic_core.to_json(data).decode()


OpenGroup = Callable[[DBSession, str], models.Group]

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)

MatchdayTypeArg = Annotated[schemas.MatchdayType | None, Field(
    description='"winner_stays_on", "single" or "all". Leave empty for the default of the period.')]
DateFromArg = Annotated[date | None, Field(description="First day to count, YYYY-MM-DD.")]
DateToArg = Annotated[date | None, Field(description="Last day to count, YYYY-MM-DD.")]
LastMonthsArg = Annotated[int | None, Field(
    ge=1, le=120, description="Count only the last N months. Do not combine with the dates.")]
MinMatchdaysArg = Annotated[int, Field(
    ge=1, le=50, description="Matchdays two players must share to be listed.")]
MIN_PAIR_MATCHDAYS = pairs.MIN_PAIR_MATCHDAYS


def _limit(maximum: int, what: str) -> Any:
    return Annotated[int, Field(
        ge=1,
        le=maximum,
        description=f"How many {what} to return, at most {maximum}.",
    )]


def register_reads(server: MCPServer, open_group: OpenGroup, group_doc: str) -> None:
    GroupArg = Annotated[str, Field(description=group_doc)]

    @server.tool(structured_output=False, annotations=READ_ONLY, description=(
        "What a group is and what it records: name, the tracking level new matchdays get and how "
        "many matchdays it has at each level, points per result, outfield players per team, how "
        "many winner-stays-on and single-match matchdays it has, the first and last day, and the "
        "roster. Call it first when you do not know the group yet."))
    def group_summary(group: GroupArg) -> str:
        with DBSession(engine) as db:
            return dumps(reads.group_summary(db, open_group(db, group)))

    @server.tool(structured_output=False, annotations=READ_ONLY, description=(
        "Player ranking by win rate for a period, best first, with each player's preferred "
        "positions (most preferred first). players_total counts every ranked player, including "
        "the ones listed. team_goals_per_match, goals_conceded_per_match and "
        "goal_difference_per_match are the scores of the player's teams, shared with every "
        "teammate of the day."))
    def ranking(
        group: GroupArg,
        matchday_type: MatchdayTypeArg = None,
        date_from: DateFromArg = None,
        date_to: DateToArg = None,
        last_months: LastMonthsArg = None,
        limit: _limit(50, "players") = 20,
        qualified_only: Annotated[bool, Field(
            description="List only the players with enough matchdays to be ranked.",
        )] = False,
    ) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            period = reads.resolve_period(db, found, matchday_type, date_from, date_to, last_months)
            return dumps(reads.ranking(db, found, period, limit, qualified_only))

    @server.tool(structured_output=False, annotations=READ_ONLY, description=(
        "One player's record: totals, streaks, the latest matchdays, and how the player's teams did "
        "with and against each other player. In partners, win_rate is with that partner and "
        "win_rate_without is the player's other matches; in opponents, win_rate is against that "
        "opponent. delta is the difference, and best/worst are ordered by it. goalkeeping, "
        "present only when the player kept goal in the period, is his record in those matches."))
    def player(
        group: GroupArg,
        name: Annotated[str, Field(description="The player's name as in the roster, or a part of it.")],
        matchday_type: MatchdayTypeArg = None,
        date_from: DateFromArg = None,
        date_to: DateToArg = None,
        last_months: LastMonthsArg = None,
        min_matchdays: MinMatchdaysArg = MIN_PAIR_MATCHDAYS,
    ) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            period = reads.resolve_period(db, found, matchday_type, date_from, date_to, last_months)
            return dumps(reads.player(db, found, name, period, min_matchdays))

    @server.tool(
        structured_output=False,
        annotations=READ_ONLY,
        description=(
            "Players who kept goal in the period, the fewest goals conceded per match in goal "
            "first, ties broken by more matches in goal. Each row is the record of the matches "
            "the player was in goal only: matches, goals conceded, clean sheets (matches without "
            "conceding), the longest run of them, and the results. goalkeepers_total counts "
            "every goalkeeper of the period, including the ones listed."
        ),
    )
    def goalkeepers(
        group: GroupArg,
        matchday_type: MatchdayTypeArg = None,
        date_from: DateFromArg = None,
        date_to: DateToArg = None,
        last_months: LastMonthsArg = None,
        limit: _limit(50, "goalkeepers") = 10,
    ) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            period = reads.resolve_period(db, found, matchday_type, date_from, date_to, last_months)
            return dumps(reads.goalkeepers(db, found, period, limit))

    @server.tool(
        structured_output=False,
        annotations=READ_ONLY,
        description=(
            "Pairs that do best and worst on the same team. expected is the average of the two "
            "players' own win rates, and delta is how far the pair lands from it. assist_links "
            "lists who sets up whom on the assist_matchdays matchdays that track assists; both "
            "are missing when no matchday of the period does."
        ),
    )
    def pairs(
        group: GroupArg,
        matchday_type: MatchdayTypeArg = None,
        date_from: DateFromArg = None,
        date_to: DateToArg = None,
        last_months: LastMonthsArg = None,
        min_matchdays: MinMatchdaysArg = MIN_PAIR_MATCHDAYS,
        limit: _limit(20, "pairs per list") = 10,
    ) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            period = reads.resolve_period(db, found, matchday_type, date_from, date_to, last_months)
            return dumps(reads.pair_board(db, found, period, min_matchdays, limit))

    @server.tool(structured_output=False, annotations=READ_ONLY, description=(
        "Head-to-head records between players on opposite teams: the most lopsided, the most "
        "played and the most balanced. Each row is told from the leader's side."))
    def rivalries(
        group: GroupArg,
        matchday_type: MatchdayTypeArg = None,
        date_from: DateFromArg = None,
        date_to: DateToArg = None,
        last_months: LastMonthsArg = None,
        min_matchdays: MinMatchdaysArg = MIN_PAIR_MATCHDAYS,
        limit: _limit(20, "rivalries per list") = 10,
    ) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            period = reads.resolve_period(db, found, matchday_type, date_from, date_to, last_months)
            return dumps(reads.rivalries(db, found, period, min_matchdays, limit))

    @server.tool(structured_output=False, annotations=READ_ONLY, description=(
        "Record of the matchdays a set of players was on the same team, optionally only the matches "
        "against another set that shared the opposing team. matchdays says how many of them back the "
        "numbers: few matchdays mean noise."))
    def combo(group: GroupArg,
              together: Annotated[list[str], Field(
                  min_length=1, max_length=8, description="Players on the same team.")],
              against: Annotated[list[str], Field(
                  max_length=8, description="Players on the opposing team.")] = [],
              matchday_type: MatchdayTypeArg = None, date_from: DateFromArg = None,
              date_to: DateToArg = None,
              last_months: LastMonthsArg = None) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            period = reads.resolve_period(db, found, matchday_type, date_from, date_to, last_months)
            return dumps(reads.combo(db, found, together, against, period))

    @server.tool(
        structured_output=False,
        annotations=READ_ONLY,
        description=(
            "The latest matchdays, newest first: teams with their players and day table, every "
            "match with its score and scorers, champion and MVP. A goal reads \"name\", "
            "\"name (assist other)\" or \"name (own goal)\". tracking_level says what the day "
            "counts for in the statistics. scorers_incomplete marks a day whose recorded "
            "scorers do not add up to the scores."
        ),
    )
    def recent_matchdays(
        group: GroupArg,
        limit: _limit(20, "matchdays") = 5,
        date_from: DateFromArg = None,
        date_to: DateToArg = None,
        last_months: LastMonthsArg = None,
    ) -> str:
        with DBSession(engine) as db:
            found = open_group(db, group)
            start, end = reads.date_range(date_from, date_to, last_months)
            reads.ensure_period_has_matchdays(db, found, start, end)
            return dumps(reads.recent_matchdays(db, found, start, end, limit))

    @server.prompt(description=(
        "Pick the best lineup of a period, by position, from the ranking and each player's "
        "preferred positions."))
    def team_of_period(
        group: Annotated[str, Field(description=group_doc)],
        period: Annotated[str, Field(
            description="The period to cover, in words: \"the last month\", \"2026\"…",
        )] = "the last month",
        matchday_type: Annotated[str, Field(
            description='"winner_stays_on", "single" or "all". Empty for the default.',
        )] = "",
        formation: Annotated[str, Field(
            description="Outfield lines from back to front, like 3-2-1. Empty to pick one.",
        )] = "",
    ) -> str:
        matchday_type_line = (f'Use matchday_type "{matchday_type}".' if matchday_type
                         else "Leave matchday_type empty.")
        formation_line = (f"Use the formation {formation}." if formation
                          else "Call group_summary and pick a formation for its "
                               "outfield_players_per_team, plus a goalkeeper.")
        return (
            f"Build the team of the period for the Peladex group {group}, covering {period}.\n"
            "1. Call ranking for that period with qualified_only=true and a limit of 50. "
            f"{matchday_type_line}\n"
            "2. Players left out of that list have too few matchdays to be picked.\n"
            f"3. {formation_line} Fill each position with the best-ranked player who lists it "
            "among their positions, earlier in the list meaning more preferred. A player with "
            "no positions can fill any outfield spot.\n"
            "4. Show the lineup by line (goalkeeper, defense, midfield, attack) and justify "
            "each pick with the player's numbers. Say who was left out narrowly."
        )
