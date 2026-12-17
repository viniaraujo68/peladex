/** @typedef {import('./matchDraft.js').LineupChangeDraft} LineupChangeDraft */
/** @typedef {{ home: number, away: number, lineupChanges: LineupChangeDraft[] }} KeeperMatch */
/**
 * @typedef {object} KeeperSetup
 * @property {number[]} rotating
 * @property {(number|null)[]} fixed
 * @property {(playerId: number) => number|undefined} [teamOf]
 */

export const GOALKEEPER = 'goalkeeper';

/** @param {KeeperMatch[]} matches */
export function anyGoalkeeper(matches) {
	return matches.some((m) => m.lineupChanges.some((c) => c.kind === GOALKEEPER));
}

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

/** @param {KeeperMatch} match @param {number} playerId @param {KeeperSetup} setup */
function playsInLineup(match, playerId, setup) {
	const team = setup.teamOf?.(playerId);
	return team === match.home || team === match.away;
}

/** @param {KeeperMatch} match @param {number} playerId @param {KeeperSetup} setup */
export function keeperAvailable(match, playerId, setup) {
	return (
		setup.rotating.includes(playerId) &&
		!playsInLineup(match, playerId, setup) &&
		!match.lineupChanges.some((c) => c.playerId === playerId && c.kind !== GOALKEEPER)
	);
}

/** @param {KeeperMatch} match @param {LineupChangeDraft} change @param {KeeperSetup} setup */
export function goalkeeperChangeValid(match, change, setup) {
	return (
		rotatingSides(match, setup).includes(change.team) &&
		!playsInLineup(match, change.playerId, setup) &&
		!setup.fixed.includes(change.playerId) &&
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
 * @param {M} match @param {KeeperSetup} setup @param {Map<number, number|null>[]} proposals
 * @param {number[]} [leftEmpty]
 * @returns {M}
 */
function resolve(match, setup, proposals, leftEmpty = []) {
	if (match.home === match.away) return match;
	const sides = rotatingSides(match, setup).filter((team) => !leftEmpty.includes(team));
	/** @type {Map<number, number>} */
	const keepers = new Map();
	/** @param {number|null|undefined} id @returns {id is number} */
	const fits = (id) =>
		id != null && keeperAvailable(match, id, setup) && ![...keepers.values()].includes(id);
	for (const choice of proposals) {
		for (const team of sides) {
			const proposed = choice.get(team);
			if (!keepers.has(team) && fits(proposed)) keepers.set(team, proposed);
		}
	}
	for (const team of sides) {
		if (keepers.has(team)) continue;
		const free = setup.rotating.find(fits);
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
		out[index] = resolve(out[index], setup, [proposals]);
	}
	return out;
}

/**
 * Keeps every goalkeeper that is still valid where he is and replaces only the ones who no longer
 * fit: first with the goalkeeper the rotation carries from the match before, then with any free
 * one, or with nobody. A side without a goalkeeper stays without one.
 *
 * @template {KeeperMatch} M
 * @param {M[]} matches @param {KeeperSetup} setup
 * @returns {M[]}
 */
export function refreshGoalkeepers(matches, setup) {
	const out = matches.slice();
	for (let index = 0; index < out.length; index += 1) {
		const match = out[index];
		const held = current(match);
		const continuity = index === 0 ? new Map() : carried(out[index - 1], match);
		const empty = [match.home, match.away].filter((team) => held.get(team) == null);
		out[index] = resolve(match, setup, [held, continuity], empty);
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
	if (!rotatingSides(match, setup).includes(team)) return matches;
	if (keeper !== null && !keeperAvailable(match, keeper, setup)) return matches;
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
