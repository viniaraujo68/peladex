from datetime import date, timedelta

MAX_NAME_LENGTH = 80
MAX_TEAM_NAME_LENGTH = 40
MAX_TEAM_PLAYERS = 40
MAX_MATCHDAY_TEAMS = 20
MAX_MATCHDAY_MATCHES = 60
MAX_MATCHDAY_GOALS = 300
MIN_MATCHDAY_DATE = date(2000, 1, 1)
MAX_DAYS_AHEAD = timedelta(days=365)
MAX_NOTES_LENGTH = 2000


def matchday_date_allowed(value: date, today: date) -> bool:
    return MIN_MATCHDAY_DATE <= value <= today + MAX_DAYS_AHEAD
