/** @typedef {import('./matchDraft.js').LineupChangeDraft} LineupChangeDraft */
/** @typedef {{ home: number, away: number, lineupChanges: LineupChangeDraft[] }} KeeperMatch */
/**
 * @typedef {object} KeeperSetup
 * @property {number[]} rotating
 * @property {(number|null)[]} fixed
 */

export const GOALKEEPER = 'goalkeeper';

/** @param {KeeperMatch} match @param {number} team @returns {number|null} */
export function goalkeeperOf(match, team) {
	return (
		match.lineupChanges.find((c) => c.kind === GOALKEEPER && c.team === team)?.playerId ?? null
	);
}

/** @param {KeeperMatch} match @param {number} team @param {KeeperSetup} setup */
export function fixedKeeperPlays(match, team, setup) {
	const fixed = setup.fixed[team] ?? null;
	return (
		fixed !== null && !match.lineupChanges.some((c) => c.playerId === fixed && c.kind === 'out')
	);
}

/** @param {KeeperMatch} match @param {KeeperSetup} setup @returns {number[]} */
export function rotatingSides(match, setup) {
	if (match.home === match.away) return [];
	return [match.home, match.away].filter((team) => !fixedKeeperPlays(match, team, setup));
}

/** @param {KeeperMatch} match @param {LineupChangeDraft} change @param {KeeperSetup} setup */
export function goalkeeperChangeValid(match, change, setup) {
	return (
		setup.rotating.includes(change.playerId) &&
		rotatingSides(match, setup).includes(change.team) &&
		match.lineupChanges.filter((c) => c.kind === GOALKEEPER && c.team === change.team).length === 1
	);
}

/**
 * @template {KeeperMatch} M
 * @param {M} match @param {Map<number, number>} keepers
 * @returns {M}
 */
function withKeepers(match, keepers) {
	return {
		...match,
		lineupChanges: [
			...match.lineupChanges.filter((c) => c.kind !== GOALKEEPER),
			...[match.home, match.away]
				.filter((team) => keepers.has(team))
				.map((team) => ({
					playerId: /** @type {number} */ (keepers.get(team)),
					team,
					kind: GOALKEEPER
				}))
		]
	};
}

/**
 * @template {KeeperMatch} M
 * @param {M} match @param {KeeperSetup} setup @param {Map<number, number|null>} proposals
 * @returns {M}
 */
function resolve(match, setup, proposals) {
	const sides = rotatingSides(match, setup);
	const busy = new Set(
		match.lineupChanges.filter((c) => c.kind !== GOALKEEPER).map((c) => c.playerId)
	);
	const pool = setup.rotating.filter((id) => !busy.has(id));
	/** @type {Map<number, number>} */
	const keepers = new Map();
	for (const team of sides) {
		const proposed = proposals.get(team) ?? null;
		if (proposed !== null && pool.includes(proposed) && ![...keepers.values()].includes(proposed)) {
			keepers.set(team, proposed);
		}
	}
	for (const team of sides) {
		if (keepers.has(team)) continue;
		const free = pool.find((id) => ![...keepers.values()].includes(id));
		if (free !== undefined) keepers.set(team, free);
	}
	return withKeepers(match, keepers);
}

/** @param {KeeperMatch} match @returns {Map<number, number|null>} */
function current(match) {
	return new Map([match.home, match.away].map((team) => [team, goalkeeperOf(match, team)]));
}

/** @param {KeeperMatch} previous @param {KeeperMatch} next @returns {Map<number, number|null>} */
function carried(previous, next) {
	const before = current(previous);
	const nextTeams = [next.home, next.away];
	/** @type {Map<number, number|null>} */
	const proposals = new Map();
	for (const team of nextTeams) if (before.has(team)) proposals.set(team, before.get(team) ?? null);
	const leaving = [previous.home, previous.away].filter((team) => !nextTeams.includes(team));
	const coming = nextTeams.filter((team) => !before.has(team));
	coming.forEach((team, index) => {
		const left = leaving[index];
		proposals.set(team, left === undefined ? null : (before.get(left) ?? null));
	});
	return proposals;
}

/**
 * Recomputes the rotating goalkeepers of every match from `from` on: a team that also played the
 * match before keeps its goalkeeper, a team coming on takes the goalkeeper of the team that left.
 * The first match keeps the goalkeepers it has and fills the missing ones in order.
 *
 * @template {KeeperMatch} M
 * @param {M[]} matches @param {number} from @param {KeeperSetup} setup
 * @returns {M[]}
 */
export function propagateGoalkeepers(matches, from, setup) {
	const out = matches.slice();
	for (let index = Math.max(0, from); index < out.length; index += 1) {
		const proposals = index === 0 ? current(out[0]) : carried(out[index - 1], out[index]);
		out[index] = resolve(out[index], setup, proposals);
	}
	return out;
}

/**
 * Puts `keeper` in goal for `team` in one match (the other side takes this side's goalkeeper when
 * they trade places) and recomputes the matches after it.
 *
 * @template {KeeperMatch} M
 * @param {M[]} matches @param {number} index @param {number} team @param {number|null} keeper
 * @param {KeeperSetup} setup
 * @returns {M[]}
 */
export function setGoalkeeper(matches, index, team, keeper, setup) {
	const match = matches[index];
	const other = team === match.home ? match.away : match.home;
	const previous = goalkeeperOf(match, team);
	const otherKeeper = goalkeeperOf(match, other);
	/** @type {Map<number, number>} */
	const keepers = new Map();
	if (keeper !== null) keepers.set(team, keeper);
	if (otherKeeper !== null && otherKeeper !== keeper) keepers.set(other, otherKeeper);
	else if (otherKeeper !== null && previous !== null) keepers.set(other, previous);
	const out = matches.slice();
	out[index] = withKeepers(match, keepers);
	return propagateGoalkeepers(out, index + 1, setup);
}

/**
 * @template {KeeperMatch} M
 * @param {M[]} matches @param {number} index @param {KeeperSetup} setup
 * @returns {M[]}
 */
export function swapGoalkeepers(matches, index, setup) {
	const match = matches[index];
	if (rotatingSides(match, setup).length < 2) return matches;
	/** @type {Map<number, number>} */
	const keepers = new Map();
	const home = goalkeeperOf(match, match.home);
	const away = goalkeeperOf(match, match.away);
	if (away !== null) keepers.set(match.home, away);
	if (home !== null) keepers.set(match.away, home);
	const out = matches.slice();
	out[index] = withKeepers(match, keepers);
	return propagateGoalkeepers(out, index + 1, setup);
}
