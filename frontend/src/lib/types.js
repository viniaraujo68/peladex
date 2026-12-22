/**
 * @typedef {object} User
 * @property {number} id
 * @property {string} username
 */

/**
 * @typedef {object} Group
 * @property {number} id
 * @property {string} name
 * @property {string} slug
 * @property {string} description
 * @property {'public'|'private'} visibility
 * @property {string|null} share_token
 * @property {number} win_points
 * @property {number} draw_points
 * @property {number} loss_points
 * @property {TrackingLevel} default_tracking_level
 * @property {'points'|'win_rate'} standings_order
 * @property {number} outfield_players
 * @property {number|null} default_venue_id
 * @property {string|null} default_venue_name
 * @property {number} matchday_count
 * @property {number} player_count
 */

/**
 * @typedef {object} Named
 * @property {number} id
 * @property {string} name
 */

/**
 * @typedef {object} Player
 * @property {number} id
 * @property {string} name
 * @property {boolean} active
 * @property {string|null} birth_date
 * @property {number|null} age
 * @property {string[]} positions
 * @property {string|null} photo_version
 */

/**
 * @typedef {object} Position
 * @property {string} code
 * @property {'goalkeeper'|'defense'|'midfield'|'attack'} line
 */

/**
 * @typedef {object} TeamMember
 * @property {number} player_id
 * @property {string} name
 * @property {'goalkeeper'|'defense'|'midfield'|'attack'|'bench'} line
 * @property {string|null} position
 * @property {string|null} photo_version
 * @property {boolean} goalkeeper
 */

/**
 * @typedef {object} Standing
 * @property {number} team_id
 * @property {string} name
 * @property {string} color
 * @property {number} played
 * @property {number} wins
 * @property {number} draws
 * @property {number} losses
 * @property {number} goals_for
 * @property {number} goals_against
 * @property {number} goal_diff
 * @property {number} points
 * @property {number} win_rate
 * @property {TeamMember[]} members
 */

/**
 * @typedef {object} Goal
 * @property {number} id
 * @property {number} player_id
 * @property {string} player_name
 * @property {number} team_id
 * @property {boolean} own_goal
 * @property {number|null} assist_player_id
 * @property {string|null} assist_name
 */

/**
 * @typedef {object} LineupChange
 * @property {number} team_id
 * @property {number} player_id
 * @property {string} player_name
 * @property {'in'|'out'|'goalkeeper'} kind
 */

/**
 * @typedef {object} Match
 * @property {number} id
 * @property {number} sort_index
 * @property {number} home_team_id
 * @property {string} home_team_name
 * @property {number} away_team_id
 * @property {string} away_team_name
 * @property {number} home_score
 * @property {number} away_score
 * @property {Goal[]} goals
 * @property {LineupChange[]} lineup_changes
 */

/**
 * @typedef {object} Scorer
 * @property {number} player_id
 * @property {string} name
 * @property {number} goals
 */

/**
 * @typedef {object} Assister
 * @property {number} player_id
 * @property {string} name
 * @property {number} assists
 */

/** @typedef {'winner_stays_on'|'single'|'all'} MatchdayType */

/**
 * @typedef {object} MatchdayTypes
 * @property {MatchdayType} matchday_type
 * @property {number} winner_stays_on_matchdays
 * @property {number} single_match_matchdays
 */

/**
 * @typedef {object} Matchday
 * @property {number} id
 * @property {string} date
 * @property {number|null} venue_id
 * @property {string|null} venue_name
 * @property {number|null} mvp_player_id
 * @property {string|null} mvp_name
 * @property {string} notes
 * @property {TrackingLevel} tracking_level
 * @property {Standing[]} standings
 * @property {Match[]} matches
 * @property {number|null} champion_team_id
 * @property {Scorer[]} top_scorers
 * @property {Assister[]} top_assisters
 * @property {number} total_goals
 * @property {number} total_assists
 * @property {boolean} goal_mismatch
 * @property {boolean} single_match
 */

/**
 * @typedef {object} MatchdayPage
 * @property {Matchday[]} items
 * @property {number} total
 * @property {number} matching
 * @property {number} page
 * @property {number} pages
 * @property {number} mismatch_count
 * @property {boolean} mixed_types
 */

/**
 * @typedef {object} PublicPlayer
 * @property {number} id
 * @property {string} name
 * @property {string|null} photo_version
 */

/**
 * @typedef {object} MatchdayPayload
 * @property {string} date
 * @property {number|null} venue_id
 * @property {number|null} mvp_player_id
 * @property {string} notes
 * @property {TrackingLevel} tracking_level
 * @property {{ name: string, color: string, player_ids: number[],
 *   goalkeeper_id: number|null }[]} teams
 * @property {{ home_team_index: number, away_team_index: number, home_score: number,
 *   away_score: number,
 *   goals: { player_id: number, own_goal: boolean, assist_player_id: number|null }[],
 *   lineup_changes: { team_index: number, player_id: number, kind: 'in'|'out'|'goalkeeper' }[]
 * }[]} matches
 */

/**
 * @typedef {object} FormEntry
 * @property {string} date
 * @property {number} position
 * @property {number} teams
 * @property {boolean} champion
 */

/**
 * @typedef {object} Goalkeeping
 * @property {number} matchdays
 * @property {number} matches
 * @property {number} wins
 * @property {number} draws
 * @property {number} losses
 * @property {number} win_rate
 * @property {number} goals_conceded
 * @property {number} goals_conceded_per_match
 * @property {number} clean_sheets
 * @property {number} clean_sheet_rate
 * @property {number} best_clean_sheet_streak
 */

/**
 * @typedef {object} PlayerRow
 * @property {number} player_id
 * @property {string} name
 * @property {number} matchdays
 * @property {number} matches
 * @property {number} wins
 * @property {number} draws
 * @property {number} losses
 * @property {number} points
 * @property {number} win_rate
 * @property {number} scorer_matchdays
 * @property {number} scorer_matches
 * @property {number} scorer_team_goals
 * @property {number} assist_matchdays
 * @property {number} assist_matches
 * @property {number} assist_team_goals
 * @property {boolean} scorer_qualified
 * @property {boolean} assist_qualified
 * @property {number|null} goals
 * @property {number|null} own_goals
 * @property {number|null} own_goals_per_match
 * @property {number|null} own_goals_per_matchday
 * @property {number|null} assists
 * @property {number|null} contributions
 * @property {number|null} goals_per_matchday
 * @property {number|null} assists_per_matchday
 * @property {number|null} contributions_per_matchday
 * @property {number|null} goals_per_match
 * @property {number|null} assists_per_match
 * @property {number|null} contributions_per_match
 * @property {number} team_goals
 * @property {number} team_goals_per_match
 * @property {number} team_goals_per_matchday
 * @property {number} goals_conceded
 * @property {number} goals_conceded_per_match
 * @property {number} goals_conceded_per_matchday
 * @property {number} goal_difference
 * @property {number} goal_difference_per_match
 * @property {number} goal_difference_per_matchday
 * @property {number|null} goal_share
 * @property {number|null} assist_share
 * @property {number|null} contribution_share
 * @property {number} mvp_count
 * @property {number|null} top_scorer_matchdays
 * @property {number|null} top_assister_matchdays
 * @property {number|null} top_contributor_matchdays
 * @property {number} titles
 * @property {number} title_rate
 * @property {number} presence
 * @property {boolean} qualified
 * @property {number|null} recent_win_rate
 * @property {number} title_streak
 * @property {number} best_title_streak
 * @property {number} matches_per_matchday
 * @property {number} outfield_matchdays
 * @property {number} outfield_matches
 * @property {number} outfield_matches_per_matchday
 * @property {FormEntry[]} recent_form
 * @property {number|null} goal_streak
 * @property {number|null} goal_drought
 * @property {number} best_clean_sheet_streak
 * @property {number} presence_streak
 * @property {number} absent_matchdays
 * @property {number|null} rank
 * @property {number|null} previous_rank
 * @property {Goalkeeping|null} goalkeeping
 * @property {import('./positions.js').Line[]|null} lines
 */


/** @typedef {'score'|'scorers'|'assists'} TrackingLevel */

/**
 * @typedef {object} TrackingCoverage
 * @property {number} scorer_matchdays
 * @property {number} assist_matchdays
 * @property {number} min_qualifying_scorer_matchdays
 * @property {number} min_qualifying_assist_matchdays
 */

/**
 * @typedef {object} Stats
 * @property {MatchdayTypes} matchday_types
 * @property {TrackingCoverage} coverage
 * @property {TrackingCoverage} previous_coverage
 * @property {PlayerRow[]} ranking
 * @property {PlayerRow[]} previous_ranking
 * @property {number} total_matchdays
 * @property {number} min_qualifying_matchdays
 * @property {number} total_matches
 * @property {number} total_goals
 * @property {number} total_assists
 * @property {number} draw_rate
 * @property {string|null} first_date
 * @property {string|null} last_date
 */

/**
 * @typedef {object} PairLeaderRow
 * @property {number} player_a_id
 * @property {string} player_a
 * @property {number} player_b_id
 * @property {string} player_b
 * @property {number} matchdays
 * @property {number} win_rate
 * @property {number} expected
 * @property {number} delta
 * @property {number|null} assists_a_to_b
 * @property {number|null} assists_b_to_a
 */

/**
 * @typedef {object} PairLeaderboard
 * @property {PairLeaderRow[]} together
 * @property {PairLeaderRow[]} apart
 * @property {AssistLink[]} assists
 * @property {number} assist_matchdays
 * @property {number} min_matchdays
 * @property {number[]} by_matchdays
 */

/**
 * @typedef {object} RivalryRow
 * @property {number} leader_id
 * @property {string} leader
 * @property {number} trailer_id
 * @property {string} trailer
 * @property {number} matchdays
 * @property {number} matches
 * @property {number} wins
 * @property {number} draws
 * @property {number} losses
 * @property {number} win_rate
 */

/**
 * @typedef {object} RivalryBoard
 * @property {RivalryRow[]} lopsided
 * @property {RivalryRow[]} classics
 * @property {RivalryRow[]} balanced
 * @property {number} min_matchdays
 * @property {number[]} by_matchdays
 */

/**
 * @typedef {object} ComboRequest
 * @property {number[]} together
 * @property {number[]} against
 * @property {string|null} date_from
 * @property {string|null} date_to
 */

/**
 * @typedef {object} ComboResult
 * @property {number} matchdays
 * @property {number} matches
 * @property {number} wins
 * @property {number} draws
 * @property {number} losses
 * @property {number} points
 * @property {number} goals_for
 * @property {number} goals_against
 * @property {number} win_rate
 * @property {string[]} dates
 * @property {PlayerRow[]} players
 * @property {AssistLink[]} assist_links
 */

/**
 * @typedef {object} AssistLink
 * @property {number} assist_player_id
 * @property {string} assist_name
 * @property {number} scorer_player_id
 * @property {string} scorer_name
 * @property {number} goals
 */

/**
 * @typedef {object} EvolutionPoint
 * @property {string} date
 * @property {number|null} win_rate
 * @property {number|null} points
 * @property {number|null} goals
 * @property {number|null} assists
 * @property {number|null} matches
 * @property {number|null} matchdays
 * @property {number|null} scorer_matches
 * @property {number|null} scorer_matchdays
 * @property {number|null} assist_matches
 * @property {number|null} assist_matchdays
 */

/**
 * @typedef {object} TimelinePoint
 * @property {string} date
 * @property {number} matches
 * @property {number} goals
 * @property {number|null} assists
 * @property {number} goals_per_match
 * @property {number} players
 * @property {boolean} single_match
 */

/**
 * @typedef {object} ScorelineRow
 * @property {string} label
 * @property {number} count
 * @property {number} share
 */

/**
 * @typedef {object} Timeline
 * @property {TimelinePoint[]} points
 * @property {ScorelineRow[]} scorelines
 * @property {number} goals_per_match
 * @property {number} goals_per_matchday
 * @property {number|null} assists_per_matchday
 */

/**
 * @typedef {object} EvolutionSeries
 * @property {number} player_id
 * @property {string} name
 * @property {EvolutionPoint[]} points
 */

/**
 * @typedef {object} Evolution
 * @property {string[]} dates
 * @property {EvolutionSeries[]} series
 */

/**
 * @typedef {object} PairRow
 * @property {number} player_id
 * @property {string} name
 * @property {number} matchdays
 * @property {number} win_rate
 * @property {number} matchdays_without
 * @property {number|null} win_rate_without
 * @property {number|null} delta
 */

/**
 * @typedef {object} PlayerMatchdayRow
 * @property {number} matchday_id
 * @property {string} date
 * @property {string} team_name
 * @property {number} position
 * @property {number} teams
 * @property {number} played
 * @property {number} wins
 * @property {number} draws
 * @property {number} losses
 * @property {number} win_rate
 * @property {number|null} goals
 * @property {number|null} assists
 * @property {boolean} champion
 * @property {boolean} mvp
 * @property {boolean} single_match
 */

/**
 * @typedef {object} PlayerDetail
 * @property {number} player_id
 * @property {string} name
 * @property {number|null} age
 * @property {string[]} positions
 * @property {string|null} photo_version
 * @property {MatchdayTypes} matchday_types
 * @property {TrackingCoverage} coverage
 * @property {PlayerRow} summary
 * @property {PlayerMatchdayRow[]} history
 * @property {PairRow[]} partners
 * @property {PairRow[]} opponents
 * @property {number} min_matchdays
 * @property {number[]} partners_by_matchdays
 * @property {number[]} opponents_by_matchdays
 */

/**
 * @typedef {object} PublicGroup
 * @property {string} name
 * @property {string} slug
 * @property {string} description
 * @property {Stats} stats
 * @property {Evolution} evolution
 * @property {MatchdayPage} matchdays
 * @property {PublicPlayer[]} players
 * @property {Named[]} venues
 */

export {};
