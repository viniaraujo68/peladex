/** @typedef {{ playerId: number, ownGoal: boolean, assistId: number|null }} GoalDraft */
/** @typedef {'in'|'out'|'goalkeeper'} LineupChangeKind */
/** @typedef {{ playerId: number, team: number, kind: LineupChangeKind }} LineupChangeDraft */
/**
 * @typedef {{ home: number, away: number, homeScore: number, awayScore: number, goals: GoalDraft[],
 *   lineupChanges: LineupChangeDraft[] }} MatchDraft
 */
/** @typedef {'home'|'away'} Side */
/** @typedef {(playerId: number) => number|undefined} TeamOf */

export const MAX_SCORE = 99;

/** @param {number} score */
export function clampScore(score) {
	return Number.isFinite(score) ? Math.max(0, Math.min(MAX_SCORE, Math.trunc(score))) : 0;
}

/** @param {MatchDraft} match @param {Side} side */
export function scoreOf(match, side) {
	return side === 'home' ? match.homeScore : match.awayScore;
}

/** @param {MatchDraft} match @param {Side} side @param {number} score */
export function setScore(match, side, score) {
	if (side === 'home') match.homeScore = clampScore(score);
	else match.awayScore = clampScore(score);
}

/** @param {MatchDraft} match @param {Side|null} side @param {number} delta */
export function shiftScore(match, side, delta) {
	if (side) setScore(match, side, scoreOf(match, side) + delta);
}

/** @param {MatchDraft} match @param {number} playerId @param {TeamOf} teamOf */
export function matchTeamOf(match, playerId, teamOf) {
	const change = match.lineupChanges.find((c) => c.playerId === playerId);
	if (!change) return teamOf(playerId);
	return change.kind === 'out' ? undefined : change.team;
}

/** @param {MatchDraft} match @param {GoalDraft} goal @param {TeamOf} teamOf @returns {Side|null} */
export function creditedSide(match, goal, teamOf) {
	const team = matchTeamOf(match, goal.playerId, teamOf);
	if (team === match.home) return goal.ownGoal ? 'away' : 'home';
	if (team === match.away) return goal.ownGoal ? 'home' : 'away';
	return null;
}

/** @param {MatchDraft} match @param {TeamOf} teamOf */
export function goalTally(match, teamOf) {
	const tally = { home: 0, away: 0 };
	for (const goal of match.goals) {
		const side = creditedSide(match, goal, teamOf);
		if (side) tally[side]++;
	}
	return tally;
}

/**
 * Keeps the score at least as high as the goals credited to each side when a goal moves from one
 * side to the other, appears or disappears.
 *
 * @param {MatchDraft} match @param {Side|null} from @param {Side|null} to @param {TeamOf} teamOf
 */
export function moveGoalCredit(match, from, to, teamOf) {
	const tally = goalTally(match, teamOf);
	if (from && tally[from] === scoreOf(match, from)) shiftScore(match, from, -1);
	if (to && tally[to] >= scoreOf(match, to)) shiftScore(match, to, 1);
}
