import time
from datetime import date

import pytest

from app import parser
from tests.conftest import PELADA_TEXT


def test_parses_the_real_notation():
    result = parser.parse(PELADA_TEXT)
    assert result.ok
    day = result.matchdays[0]
    assert day.date == date(2026, 9, 16)
    assert day.venue == "Campo do Ze"
    assert day.mvp == "tico"
    assert [t.name for t in day.teams] == ["branco", "vermelho", "azul"]
    assert all(len(t.players) == 7 for t in day.teams)
    assert len(day.matches) == 8
    assert len(result.new_players) == 21


def test_rejects_a_team_playing_itself():
    text = "2026-09-16\nAZUL: a\nBRANCO: b\nAZUL 0x0 AZUL\n"
    result = parser.parse(text)
    assert not result.ok
    assert any(i.code == "same_team_twice" for i in result.issues)


def test_rejects_an_undeclared_team():
    text = "2026-09-16\nAZUL: a\nBRANCO: b\nVERDE 1x0 AZUL\n"
    result = parser.parse(text)
    assert not result.ok
    assert any(i.code == "unknown_team" for i in result.issues)


def test_rejects_a_player_on_two_teams():
    text = "2026-09-16\nAZUL: a, b\nBRANCO: b, c\n"
    result = parser.parse(text)
    assert not result.ok
    assert any(i.code == "player_in_two_teams" for i in result.issues)


def test_distinguishes_a_name_that_prefixes_another():
    text = (
        "2026-09-16\n"
        "VERMELHO: paulo souza, jonas\n"
        "AZUL: paulo, tuca\n"
        "VERMELHO 1x0 AZUL\n"
        "paulo souza\n"
        "AZUL 1x0 VERMELHO\n"
        "paulo\n"
    )
    result = parser.parse(text)
    assert result.ok
    first, second = result.matchdays[0].matches
    assert [g.player for g in first.goals] == ["paulo souza"]
    assert [g.player for g in second.goals] == ["paulo"]


def test_own_goal_marker_binds_before_or_after_the_name():
    text = (
        "2026-09-16\n"
        "BRANCO: tico\n"
        "AZUL: tuca, paulo\n"
        "BRANCO 1x0 AZUL: (gc) tuca\n"
        "BRANCO 1x0 AZUL\n"
        "paulo (gc)\n"
    )
    result = parser.parse(text)
    assert result.ok
    for match in result.matchdays[0].matches:
        assert len(match.goals) == 1
        goal = match.goals[0]
        assert goal.own_goal is True
        assert goal.team == "branco"


@pytest.mark.parametrize("score, scorers, kept", [
    ("1x0", "(gc) cris", []),
    ("1x0", "cris (gc)", []),
    ("2x0", "(gc) cris x2", []),
    ("2x0", "tico, cris (gc)", ["tico"]),
])
def test_an_own_goal_by_a_player_outside_the_match_is_an_error(score, scorers, kept):
    text = (
        "2026-09-16\n"
        "BRANCO: tico\n"
        "AZUL: tuca\n"
        "VERDE: cris\n"
        f"BRANCO {score} AZUL: {scorers}\n"
    )
    result = parser.parse(text)
    assert not result.ok
    issue = next(i for i in result.issues if i.code == "own_goal_off_match")
    assert issue.severity == parser.SEVERITY_ERROR
    assert issue.params == {"player": "cris", "home": "branco", "away": "azul", "team": "verde"}
    assert not any(i.code == "scorer_off_match" for i in result.issues)
    assert [g.player for g in result.matchdays[0].matches[0].goals] == kept


def test_a_regular_goal_by_a_player_outside_the_match_is_an_error():
    text = (
        "2026-09-16\n"
        "BRANCO: tico\n"
        "AZUL: tuca\n"
        "VERDE: cris\n"
        "BRANCO 1x0 AZUL: cris\n"
    )
    result = parser.parse(text)
    assert not result.ok
    issue = next(i for i in result.issues if i.code == "scorer_off_match")
    assert issue.severity == parser.SEVERITY_ERROR
    assert result.matchdays[0].matches[0].goals == []


def test_multiplier_expands_into_separate_goals():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 3x0 AZUL: tico x2, tico\n"
    result = parser.parse(text)
    assert result.ok
    assert len(result.matchdays[0].matches[0].goals) == 3


def test_warns_when_scorers_do_not_add_up_but_still_parses():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 3x0 AZUL: tico\n"
    result = parser.parse(text)
    assert result.ok
    assert any(i.code == "goal_count_mismatch" for i in result.issues)


def test_warns_when_a_scored_match_has_no_scorers_at_all():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL\n"
    result = parser.parse(text)
    assert result.ok
    assert any(i.code == "goal_count_mismatch" for i in result.issues)


def test_a_goalless_draw_without_scorers_raises_no_warning():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 0x0 AZUL\n"
    assert parser.parse(text).issues == []


def test_no_scorer_warning_for_a_group_that_does_not_track_scorers():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL\n"
    assert parser.parse(text, track_scorers=False).issues == []


def test_several_matchdays_in_one_text_inherit_the_year():
    text = (
        "2026-09-16\nBRANCO: a\nAZUL: b\nBRANCO 1x0 AZUL: a\n"
        "---\n"
        "23/09\nBRANCO: a\nAZUL: b\nBRANCO 0x1 AZUL: b\n"
    )
    result = parser.parse(text)
    assert result.ok
    assert [d.date for d in result.matchdays] == [date(2026, 9, 16), date(2026, 9, 23)]


def test_accepts_alternative_date_and_score_spellings():
    text = "16/09/2026\nBRANCO: a\nAZUL: b\nBRANCO 2 - 1 AZUL\n"
    result = parser.parse(text)
    assert result.ok
    day = result.matchdays[0]
    assert day.date == date(2026, 9, 16)
    assert (day.matches[0].home_score, day.matches[0].away_score) == (2, 1)


def test_comments_and_blank_lines_are_ignored():
    text = "# a pelada\n\n2026-09-16\nBRANCO: a\nAZUL: b\n// nada aqui\nBRANCO 1x0 AZUL: a\n"
    assert parser.parse(text).ok


def test_empty_text_is_an_error():
    assert not parser.parse("   \n\n").ok


def test_case_does_not_matter_and_names_come_out_lowercase():
    text = (
        "2026-09-16\n"
        "Azul: Tico, NANDO\n"
        "BRANCO: Lelo, biel\n"
        "azul 2x1 Branco: TICO, Nando (tico)\n"
        "MVP: Tico\n"
    )
    result = parser.parse(text)
    assert result.ok
    day = result.matchdays[0]
    assert [t.name for t in day.teams] == ["azul", "branco"]
    assert day.teams[0].players == ["tico", "nando"]
    assert day.mvp == "tico"
    assert sorted(result.new_players) == ["biel", "lelo", "nando", "tico"]
    goals = day.matches[0].goals
    assert [(g.player, g.team, g.assist) for g in goals] == [
        ("tico", "azul", None),
        ("nando", "azul", "tico"),
    ]


def test_an_existing_player_matches_regardless_of_case():
    text = "2026-09-16\nAZUL: TICO\nBRANCO: lelo\nAZUL 0x0 BRANCO\n"
    result = parser.parse(text, known_players=["tico"])
    assert result.ok
    assert result.matchdays[0].teams[0].players == ["tico"]
    assert result.new_players == ["lelo"]


def goal_count_text(annotation: str) -> str:
    return f"2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL\ntico({annotation})\n"


@pytest.mark.parametrize("annotation", ["1000000", "9" * 4301, "\u1369", "\u0661\u0662"],
                         ids=["seven_digits", "4301_digits", "ethiopic_digit", "arabic_digits"])
def test_a_goal_count_annotation_must_be_one_or_two_ascii_digits(annotation):
    result = parser.parse(goal_count_text(annotation))
    assert not result.ok
    assert [i.code for i in result.issues if i.severity == "error"] == ["bad_goal_count"]
    assert len(result.matchdays[0].matches[0].goals) <= 1


def test_a_two_digit_goal_count_is_still_accepted():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 12x0 AZUL\ntico (12)\n"
    result = parser.parse(text)
    assert result.ok
    assert len(result.matchdays[0].matches[0].goals) == 12


def test_more_goals_than_the_score_is_an_error():
    result = parser.parse("2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL: tico, tico\n")
    assert not result.ok
    assert any(i.code == "too_many_goals" and i.severity == "error" for i in result.issues)


def test_multipliers_cannot_inflate_the_goal_list_past_the_score():
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL: " + "tico x99, " * 5000
    result = parser.parse(text)
    assert not result.ok
    assert len(result.matchdays[0].matches[0].goals) <= 1


def test_a_comma_free_team_line_matches_known_names_up_to_the_token_cap():
    eight = "a b c d e f g h"
    nine = "i j k l m n o p q"
    text = f"2026-09-16\nAZUL: {eight}\nBRANCO: {nine}\n"
    result = parser.parse(text, known_players=[eight, nine])
    azul, branco = result.matchdays[0].teams
    assert azul.players == [eight]
    assert branco.players == nine.split()


@pytest.mark.parametrize("text,code", [
    ("2026-09-16\nAZUL: " + "x" * 81 + ", ana\nBRANCO: bia\n", "name_too_long"),
    ("2026-09-16\nLocal: " + "c" * 81 + "\nAZUL: ana\nBRANCO: bia\n", "venue_name_too_long"),
    ("2026-09-16 @ " + "c" * 81 + "\nAZUL: ana\nBRANCO: bia\n", "venue_name_too_long"),
    ("2026-09-16\n" + "t" * 41 + ": ana\nBRANCO: bia\n", "team_name_too_long"),
    ("2026-09-16\n: ana\nBRANCO: bia\n", "missing_team_name"),
    ("2026-09-16\nAZUL: ana\nBRANCO: bia\nObs: " + "n" * 2001 + "\n", "notes_too_long"),
], ids=["player_name", "venue_line", "venue_on_date", "team_name", "empty_team_name", "notes"])
def test_values_past_the_write_limits_are_import_errors(text, code):
    result = parser.parse(text)
    assert not result.ok
    assert code in {i.code for i in result.issues if i.severity == "error"}


def test_a_team_cannot_pass_the_player_cap():
    names = ", ".join(f"p{i}" for i in range(parser.MAX_TEAM_PLAYERS + 1))
    result = parser.parse(f"2026-09-16\nAZUL: {names}\nBRANCO: bia\n")
    assert not result.ok
    assert any(i.code == "too_many_players" for i in result.issues)
    assert len(result.matchdays[0].teams[0].players) == parser.MAX_TEAM_PLAYERS


def test_a_matchday_cannot_pass_the_team_cap():
    teams = "\n".join(f"t{i}: p{i}" for i in range(parser.MAX_MATCHDAY_TEAMS + 1))
    result = parser.parse(f"2026-09-16\n{teams}\n")
    assert not result.ok
    assert any(i.code == "too_many_teams" for i in result.issues)
    assert len(result.matchdays[0].teams) == parser.MAX_MATCHDAY_TEAMS


def test_runs_of_whitespace_inside_a_line_are_collapsed():
    text = "2026-09-16\nAZUL:\t paulo   souza ,  tuca\nBRANCO: bia\nAZUL   1  x  0\t BRANCO\n"
    result = parser.parse(text)
    assert result.ok
    assert result.matchdays[0].teams[0].players == ["paulo souza", "tuca"]
    assert len(result.matchdays[0].matches) == 1


def test_the_issue_list_is_capped_without_hiding_errors():
    result = parser.parse("2026-09-16\nAZUL: ana\nBRANCO: bia\n" + "zz\n" * 1000)
    assert len(result.issues) == parser.MAX_ISSUES + 1
    summary = result.issues[-1]
    assert summary.code == "too_many_issues"
    assert summary.severity == parser.SEVERITY_ERROR
    assert not result.ok


def test_a_capped_list_of_warnings_stays_a_warning():
    scorers = ", ".join(f"x{i}" for i in range(500))
    result = parser.parse(f"2026-09-16\nAZUL: ana\nBRANCO: bia\nAZUL 0x0 BRANCO: {scorers}\n")
    assert result.issues[-1].code == "too_many_issues"
    assert result.issues[-1].severity == parser.SEVERITY_WARNING
    assert result.ok


def test_issue_text_and_message_are_clipped():
    result = parser.parse("2026-09-16\nAZUL: ana\nBRANCO: bia\n" + "z" * 50_000 + "\n")
    issue = next(i for i in result.issues if i.code == "unexpected_line")
    assert len(issue.text) <= parser.MAX_ISSUE_TEXT_LENGTH
    assert len(issue.message) <= parser.MAX_ISSUE_TEXT_LENGTH


SINGLE_LINE_BUDGET_SECONDS = 2.0
LONG_LINES = {
    "team_tokens": "VERDE: " + "a " * 100_000,
    "team_commas": "VERDE: " + "a," * 100_000,
    "team_distinct": "VERDE: " + " ".join(f"p{i}" for i in range(40_000)),
    "goal_tokens": "tico " * 40_000,
    "whitespace": "AZUL" + " \t" * 100_000 + "1",
    "venue_markers": "Local:" + " @" * 100_000,
    "annotations": "tico(99)" * 25_000,
}


@pytest.mark.timing
@pytest.mark.parametrize("name", list(LONG_LINES))
def test_a_200k_single_line_parses_fast(name):
    head = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL\n"
    text = (head + LONG_LINES[name])[:200_000]
    known = ["a b c d e f g h", "tico", "tuca"] + [f"k{i}" for i in range(2000)]
    start = time.perf_counter()
    result = parser.parse(text, known_players=known)
    assert time.perf_counter() - start < SINGLE_LINE_BUDGET_SECONDS
    assert len(result.issues) <= parser.MAX_ISSUES + 1


TODAY = date(2026, 12, 14)
LINEUP = "BRANCO: caco, duda\nVERMELHO: juca, tico\n"


def _issue_codes(result):
    return {(i.code, i.severity) for i in result.issues}


def test_a_colon_score_is_a_score_not_a_new_team():
    result = parser.parse(
        "22/07/2026\n" + LINEUP + "BRANCO 2:1 VERMELHO: caco, duda, juca\nBRANCO 0:0 VERMELHO\n",
        today=TODAY,
    )
    assert result.ok, result.issues
    day = result.matchdays[0]
    assert [t.name for t in day.teams] == ["branco", "vermelho"]
    assert [(m.home_score, m.away_score, len(m.goals)) for m in day.matches] == [(2, 1, 3), (0, 0, 0)]


def test_a_time_on_the_date_line_and_an_mvp_without_colon_are_understood():
    result = parser.parse(
        "29/07/2026 19:30 @ Campo\n" + LINEUP + "BRANCO 1x0 VERMELHO\ncaco\nMVP duda\n",
        today=TODAY,
    )
    assert result.ok, result.issues
    day = result.matchdays[0]
    assert (day.date, day.venue, day.mvp) == (date(2026, 7, 29), "Campo", "duda")
    assert [g.player for g in day.matches[0].goals] == ["caco"]


def test_a_new_name_close_to_an_existing_player_is_flagged():
    result = parser.parse(
        "22/07/2026\nBRANCO: caoc, duda, chicoo, bento\nAZUL: teco\nBRANCO 0x0 AZUL\n",
        ["caco", "chico", "duda", "teco"],
        today=TODAY,
    )
    similar = [(i.params["player"], i.params["existing"]) for i in result.issues
               if i.code == "similar_player"]
    assert similar == [("caoc", "caco"), ("chicoo", "chico")]
    assert result.ok


def test_a_future_date_warns_and_a_date_without_year_stays_in_the_past():
    future = parser.parse("18/12/2026\n" + LINEUP + "BRANCO 0x0 VERMELHO\n", today=TODAY)
    yearless = parser.parse("30/12\n" + LINEUP + "BRANCO 0x0 VERMELHO\n", today=TODAY)
    assert ("future_date", parser.SEVERITY_WARNING) in _issue_codes(future)
    assert yearless.matchdays[0].date == date(2025, 12, 30)


def test_a_date_without_year_one_day_ahead_of_the_server_stays_in_this_year():
    result = parser.parse("15/12\n" + LINEUP + "BRANCO 0x0 VERMELHO\n", today=TODAY)
    assert result.matchdays[0].date == date(2026, 12, 15)


def test_a_29_february_without_year_goes_to_the_last_leap_year():
    result = parser.parse(
        "29/02\n" + LINEUP + "BRANCO 0x0 VERMELHO\n",
        today=date(2025, 6, 1),
    )
    assert result.matchdays[0].date == date(2024, 2, 29)


def test_a_date_without_year_one_day_ahead_across_new_year_goes_to_next_year():
    result = parser.parse(
        "01/01\n" + LINEUP + "BRANCO 0x0 VERMELHO\n",
        today=date(2026, 12, 31),
    )
    assert result.matchdays[0].date == date(2027, 1, 1)


@pytest.mark.parametrize(
    "text,code",
    [
        ("22/07/2026\n" + LINEUP, "no_matches"),
        ("31/12/1999\n" + LINEUP + "BRANCO 0x0 VERMELHO\n", "date_out_of_range"),
        ("22/07/2026\n" + LINEUP + "BRANCO 0x0 VERMELHO\nMVP: ana\n", "mvp_not_playing"),
    ],
)
def test_a_day_the_api_would_refuse_is_an_error(text, code):
    assert (code, parser.SEVERITY_ERROR) in _issue_codes(parser.parse(text, today=TODAY))
