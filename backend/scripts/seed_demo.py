import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, func, select  # noqa: E402

from app import models, named_matchday  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.named_matchday import NamedGoal, NamedMatch, NamedMatchday, NamedTeam  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.routers.groups import unique_slug  # noqa: E402

OWNER_USERNAME = "teste"
OWNER_PASSWORD = "teste123"
GROUP_NAME = "Pelada da Quinta"
GROUP_DESCRIPTION = "Toda quinta, 19h, campo do Ze"
VISIBILITY = "public"
WEEKS = 24
LAST_GENERATED_DATE = date(2026, 9, 9)
VENUES = ["Campo do Ze", "Society da Vila"]
TEAM_NAMES = ["BRANCO", "VERMELHO", "AZUL"]
MATCHES_PER_DAY = 9
ATTENDANCE = 0.86
BASE_GOALS = 0.35
SKILL_WEIGHT = 0.30
SEED = 20260916
OWN_GOAL_CHANCE = 0.05
MISSING_SCORER_CHANCE = 0.06
ASSIST_CHANCE = 0.58
TRACK_ASSISTS = True
APPLY = False

ROSTER = [
    ("tico", 0.90, 0.95), ("bento", 0.62, 0.30), ("duda", 0.70, 0.62),
    ("nando", 0.55, 0.22), ("juca", 0.48, 0.18), ("tonho", 0.66, 0.40),
    ("caco", 0.44, 0.26), ("lelo", 0.72, 0.58), ("biel", 0.58, 0.34),
    ("beto", 0.50, 0.20), ("dinho", 0.64, 0.44), ("paulo souza", 0.68, 0.36),
    ("jonas", 0.46, 0.16), ("lipe", 0.52, 0.28), ("tuca", 0.60, 0.48),
    ("paulo", 0.74, 0.52), ("guto", 0.42, 0.14), ("teco", 0.56, 0.38),
    ("miro", 0.38, 0.12), ("rafa", 0.50, 0.24), ("chico", 0.64, 0.30),
]

REAL_MATCHDAY = {
    "date": "2026-09-16",
    "venue": "Campo do Ze",
    "teams": [
        {"name": "BRANCO", "players": ["tico", "bento", "duda", "nando", "juca", "tonho", "caco"]},
        {
            "name": "VERMELHO",
            "players": ["lelo", "biel", "beto", "dinho", "paulo souza", "jonas", "lipe"],
        },
        {"name": "AZUL", "players": ["tuca", "paulo", "guto", "teco", "miro", "rafa", "chico"]},
    ],
    "matches": [
        {"home": "VERMELHO", "away": "AZUL", "home_score": 0, "away_score": 0},
        {"home": "BRANCO", "away": "AZUL", "home_score": 0, "away_score": 0},
        {
            "home": "BRANCO",
            "away": "VERMELHO",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "tico", "assist": "bento"}],
        },
        {
            "home": "BRANCO",
            "away": "AZUL",
            "home_score": 2,
            "away_score": 0,
            "goals": [{"player": "tico"}, {"player": "duda", "assist": "tico"}],
        },
        {"home": "BRANCO", "away": "VERMELHO", "home_score": 0, "away_score": 0},
        {"home": "VERMELHO", "away": "AZUL", "home_score": 0, "away_score": 0},
        {
            "home": "AZUL",
            "away": "BRANCO",
            "home_score": 0,
            "away_score": 1,
            "goals": [{"player": "tonho", "assist": "caco"}],
        },
        {
            "home": "BRANCO",
            "away": "VERMELHO",
            "home_score": 1,
            "away_score": 1,
            "goals": [{"player": "tico", "assist": "bento"}, {"player": "lelo"}],
        },
    ],
    "mvp": "tico",
}

SKILL = {name: skill for name, skill, _ in ROSTER}
ATTACK = {name: attack for name, _, attack in ROSTER}
PASSING = {name: max(0.08, skill - attack * 0.55) for name, skill, attack in ROSTER}


def draft(rng: random.Random, attendees: list[str]) -> list[list[str]]:
    ranked = sorted(attendees, key=lambda n: SKILL[n] + rng.uniform(-0.12, 0.12), reverse=True)
    teams: list[list[str]] = [[], [], []]
    for index, name in enumerate(ranked):
        order = index // 3
        slot = index % 3 if order % 2 == 0 else 2 - (index % 3)
        teams[slot].append(name)
    return teams


def team_strength(team: list[str]) -> float:
    return sum(SKILL[name] for name in team) / len(team) if team else 0.0


def sample_goals(rng: random.Random, rate: float) -> int:
    goals = 0
    while goals < 5 and rng.random() < rate / (goals + 1):
        goals += 1
    return goals


def pick_scorers(rng: random.Random, team: list[str], count: int) -> list[str]:
    if count == 0:
        return []
    weights = [ATTACK[name] + 0.05 for name in team]
    return rng.choices(team, weights=weights, k=count)


def pick_assist(rng: random.Random, team: list[str], scorer: str) -> str | None:
    if not TRACK_ASSISTS or rng.random() > ASSIST_CHANCE:
        return None
    options = [name for name in team if name != scorer]
    if not options:
        return None
    weights = [PASSING[name] + 0.05 for name in options]
    return rng.choices(options, weights=weights, k=1)[0]


def build_matchday(rng: random.Random, day: date) -> NamedMatchday:
    attendees = [name for name, _, _ in ROSTER if rng.random() < ATTENDANCE]
    while len(attendees) < 18:
        missing = [name for name, _, _ in ROSTER if name not in attendees]
        attendees.append(rng.choice(missing))
    teams = draft(rng, attendees)
    venue = rng.choice(VENUES)

    pairs = [(0, 1), (1, 2), (2, 0)]
    scorers_count: dict[str, int] = {}
    day_points: dict[int, int] = {0: 0, 1: 0, 2: 0}
    matches: list[NamedMatch] = []

    for index in range(MATCHES_PER_DAY):
        home_index, away_index = pairs[index % 3]
        if index % 2 == 1:
            home_index, away_index = away_index, home_index
        home, away = teams[home_index], teams[away_index]
        edge = (team_strength(home) - team_strength(away)) * SKILL_WEIGHT
        home_goals = sample_goals(rng, max(0.05, BASE_GOALS + edge))
        away_goals = sample_goals(rng, max(0.05, BASE_GOALS - edge))

        if home_goals > away_goals:
            day_points[home_index] += 3
        elif home_goals < away_goals:
            day_points[away_index] += 3
        else:
            day_points[home_index] += 1
            day_points[away_index] += 1

        credited: list[tuple[str, int]] = []
        for scorer in pick_scorers(rng, home, home_goals):
            credited.append((scorer, home_index))
            scorers_count[scorer] = scorers_count.get(scorer, 0) + 1
        for scorer in pick_scorers(rng, away, away_goals):
            credited.append((scorer, away_index))
            scorers_count[scorer] = scorers_count.get(scorer, 0) + 1

        goals: list[NamedGoal] = []
        for position, (scorer, side) in enumerate(credited):
            last = position == len(credited) - 1
            if last and rng.random() < OWN_GOAL_CHANCE:
                conceding = away_index if side == home_index else home_index
                own_scorer = rng.choice(teams[conceding])
                scorers_count[scorer] = scorers_count.get(scorer, 1) - 1
                goals.append(NamedGoal(player=own_scorer, own_goal=True))
                continue
            goals.append(NamedGoal(player=scorer, assist=pick_assist(rng, teams[side], scorer)))

        if len(goals) > 1 and rng.random() < MISSING_SCORER_CHANCE:
            dropped = goals.pop(rng.randrange(len(goals)))
            if not dropped.own_goal:
                scorers_count[dropped.player] = scorers_count.get(dropped.player, 1) - 1

        matches.append(NamedMatch(
            home=TEAM_NAMES[home_index],
            away=TEAM_NAMES[away_index],
            home_score=home_goals,
            away_score=away_goals,
            goals=goals,
        ))

    champion = max(day_points, key=lambda k: day_points[k])
    candidates = list(teams[champion])
    scored = {name: count for name, count in scorers_count.items() if count > 0}
    if scored:
        top = max(scored, key=lambda k: scored[k])
        candidates += [top, top]
    return NamedMatchday(
        date=day,
        venue=venue,
        teams=[
            NamedTeam(name=name, players=members)
            for name, members in zip(TEAM_NAMES, teams)
        ],
        matches=matches,
        mvp=rng.choice(candidates),
    )


def build_season() -> list[NamedMatchday]:
    rng = random.Random(SEED)
    season = [
        build_matchday(rng, LAST_GENERATED_DATE - timedelta(weeks=week - 1))
        for week in range(WEEKS, 0, -1)
    ]
    return [*season, NamedMatchday.model_validate(REAL_MATCHDAY)]


def main() -> None:
    season = build_season()
    players = {name for day in season for team in day.teams for name in team.players}
    matches = sum(len(day.matches) for day in season)
    goals = sum(len(match.goals) for day in season for match in day.matches)
    print(f"{len(season)} matchdays from {season[0].date} to {season[-1].date}: "
          f"{len(players)} players, {matches} matches, {goals} goals")
    if not APPLY:
        print("APPLY = False, nothing written.")
        return

    init_db()
    with Session(engine) as db:
        if db.exec(select(func.count()).select_from(models.User)).one():
            sys.exit("the database already has users; the demo seed only runs on an empty database")

        owner = models.User(username=OWNER_USERNAME, password_hash=hash_password(OWNER_PASSWORD))
        db.add(owner)
        db.flush()

        group = models.Group(
            owner_id=owner.id,
            name=GROUP_NAME,
            slug=unique_slug(db, GROUP_NAME),
            description=GROUP_DESCRIPTION,
            visibility=VISIBILITY,
            default_tracking_level=(
                models.TRACKING_ASSISTS if TRACK_ASSISTS else models.TRACKING_SCORERS
            ),
        )
        db.add(group)
        db.flush()

        warnings = []
        for day in season:
            recorded = named_matchday.record(db, group, day, create_missing_players=True)
            warnings += recorded.warnings
        for warning in warnings[:10]:
            print(f"  [warning] {warning.message}")

        venues = db.exec(select(models.Venue).where(models.Venue.group_id == group.id)).all()
        if venues:
            group.default_venue_id = sorted(venues, key=lambda v: v.name)[0].id
            db.add(group)

        db.commit()
        print(f"{len(season)} matchdays written to '{group.name}' (slug: {group.slug}), "
              f"{len(warnings)} warnings")
        print(f"login: {OWNER_USERNAME} / {OWNER_PASSWORD}")


if __name__ == "__main__":
    main()
