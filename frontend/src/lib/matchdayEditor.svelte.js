import { confirm } from '@viniaraujo68/plinth/confirm';
import { formatMatchdayDate } from './format.svelte.js';
import { t, teamName } from './i18n.svelte.js';
import {
	GOALKEEPER,
	anyGoalkeeper,
	goalkeeperChangeValid,
	propagateGoalkeepers,
	refreshGoalkeepers,
	setGoalkeeper
} from './goalkeepers.js';
import { explicitTeamColor } from './teamColor.js';
import {
	clampScore,
	creditedSide,
	goalTally,
	matchTeamOf,
	moveGoalCredit,
	scoreOf,
	shiftScore
} from './matchDraft.js';
import { newPicker, restorePicker } from './components/TeamPicker.svelte';

const DEFAULT_TEAM_COLORS = ['black', 'white', 'red'];
const TEAM_COLORS = [...DEFAULT_TEAM_COLORS, 'blue', 'green', 'yellow', 'gray'];
export const MAX_TEAMS = 20;
const MAX_TEAM_PLAYERS = 40;
export const MIN_DATE = '2000-01-01';

/** @param {string} color */
function colorName(color) {
	return t(`teamColor.${color}`);
}

/** @param {string} value */
export function tidyName(value) {
	return value.replace(/\s+/g, ' ').trim().toLowerCase();
}

/** @param {Date} d */
function ymd(d) {
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
		d.getDate()
	).padStart(2, '0')}`;
}

/**
 * @typedef {{ key: number, name: string, color: string, playerIds: number[],
 *   goalkeeperId: number|null }} TeamDraft
 */
/** @typedef {import('./matchDraft.js').GoalDraft} GoalDraft */
/** @typedef {import('./matchDraft.js').MatchDraft} MatchDraft */
/** @typedef {import('./matchDraft.js').LineupChangeDraft} LineupChangeDraft */
/** @typedef {ReturnType<typeof createMatchdayEditor>} MatchdayEditor */

/**
 * @param {{
 *   catalogs: { players: import('./types.js').Player[] },
 *   matchday: import('./types.js').Matchday|null,
 *   lastMatchday: import('./types.js').Matchday|null,
 *   existingDays: { id: number, date: string }[],
 *   defaultTrackingLevel: import('./types.js').TrackingLevel,
 *   defaultVenueId: number|null
 * }} props
 */
export function createMatchdayEditor(props) {
	let now = $state(new Date());
	function refreshNow() {
		now = new Date();
	}
	const today = $derived(ymd(now));
	const yesterday = $derived(ymd(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)));
	const maxDate = $derived(ymd(new Date(now.getFullYear() + 1, now.getMonth(), now.getDate())));

	let teamKeys = 0;
	const nextTeamKey = () => ++teamKeys;

	/** @returns {TeamDraft[]} */
	function seedTeams() {
		if (props.matchday) {
			return props.matchday.standings
				.slice()
				.sort((a, b) => a.team_id - b.team_id)
				.map((s) => ({
					key: nextTeamKey(),
					name: s.name,
					color: explicitTeamColor(s.color),
					playerIds: s.members.map((m) => m.player_id),
					goalkeeperId: s.members.find((m) => m.goalkeeper)?.player_id ?? null
				}));
		}
		return DEFAULT_TEAM_COLORS.map((color) => ({
			key: nextTeamKey(),
			name: colorName(color),
			color: '',
			playerIds: [],
			goalkeeperId: null
		}));
	}

	/** @param {TeamDraft[]} seeded @param {MatchDraft[]} seededMatches */
	function seedKeepers(seeded, seededMatches) {
		const fixed = seeded.flatMap((team) => (team.goalkeeperId === null ? [] : [team.goalkeeperId]));
		const rotating = seededMatches.flatMap((m) =>
			m.lineupChanges.filter((c) => c.kind === GOALKEEPER).map((c) => c.playerId)
		);
		return [...new Set([...fixed, ...rotating])];
	}

	/** @returns {MatchDraft[]} */
	function seedMatches() {
		if (!props.matchday) return [];
		const order = props.matchday.standings
			.slice()
			.sort((a, b) => a.team_id - b.team_id)
			.map((s) => s.team_id);
		return props.matchday.matches.map((m) => ({
			home: order.indexOf(m.home_team_id),
			away: order.indexOf(m.away_team_id),
			homeScore: m.home_score,
			awayScore: m.away_score,
			goals: m.goals.map((g) => ({
				playerId: g.player_id,
				ownGoal: g.own_goal,
				assistId: g.assist_player_id
			})),
			lineupChanges: (m.lineup_changes ?? []).map((c) => ({
				playerId: c.player_id,
				team: order.indexOf(c.team_id),
				kind: c.kind
			}))
		}));
	}

	// svelte-ignore state_referenced_locally
	let date = $state(props.matchday?.date ?? today);
	// svelte-ignore state_referenced_locally
	let showDateInput = $state(
		!!props.matchday?.date &&
			props.matchday.date !== today &&
			props.matchday.date !== yesterday
	);
	let venueId = $state(
		/** @type {string} */ (
			props.matchday
				? String(props.matchday.venue_id ?? '')
				: String(props.defaultVenueId ?? props.lastMatchday?.venue_id ?? '')
		)
	);

	let players = $state([...props.catalogs.players]);

	let teams = $state(seedTeams());
	let matches = $state(seedMatches());
	// svelte-ignore state_referenced_locally
	let keeperIds = $state(seedKeepers(teams, matches));
	let showAllKeepers = $state(false);
	let pickingKeepers = $state(false);
	// svelte-ignore state_referenced_locally
	let autoRotation = !anyGoalkeeper(matches);
	/** @type {number[]} */
	let autoFixed = [];
	let balancedCounts = keeperCounts();
	// svelte-ignore state_referenced_locally
	const loadedWithKeepers = keeperIds.length > 0;
	let mvpId = $state(/** @type {string} */ (String(props.matchday?.mvp_player_id ?? '')));
	let notes = $state(props.matchday?.notes ?? '');
	let trackingLevel = $state(props.matchday?.tracking_level ?? props.defaultTrackingLevel);
	const trackScorers = $derived(trackingLevel !== 'score');
	const trackAssists = $derived(trackingLevel === 'assists');

	let activeTeam = $state(0);
	let openMatches = $state(/** @type {number[]} */ ([]));
	let editingGoal = $state(/** @type {{ match: number, goal: number }|null} */ (null));
	let editingLineup = $state(/** @type {number|null} */ (null));
	let completerPick = $state(
		/** @type {Record<'home'|'away', string|null>} */ ({ home: null, away: null })
	);
	let replacedPick = $state(
		/** @type {Record<'home'|'away', string|null>} */ ({ home: null, away: null })
	);
	let picker = $state(
		/** @type {import('./components/TeamPicker.svelte').PickerState|null} */ (null)
	);

	const nameById = $derived(new Map(players.map((p) => [p.id, p.name])));
	const assigned = $derived.by(() => {
		/** @type {Map<number, number>} */
		const map = new Map();
		teams.forEach((team, index) => {
			for (const id of team.playerIds) map.set(id, index);
		});
		return map;
	});
	/** @param {number} playerId */
	const teamOf = (playerId) => assigned.get(playerId);

	const rosterPlayers = $derived(
		players.filter((p) => p.active || assigned.has(p.id) || keeperIds.includes(p.id))
	);
	const playingIds = $derived(
		new Set([
			...assigned.keys(),
			...matches.flatMap((m) =>
				m.lineupChanges.filter((c) => c.kind !== 'out').map((c) => c.playerId)
			)
		])
	);
	const fixedKeepers = $derived(teams.map((team) => team.goalkeeperId));
	const rotatingKeepers = $derived(keeperIds.filter((id) => !fixedKeepers.includes(id)));
	const keeperSetup = $derived({ rotating: rotatingKeepers, fixed: fixedKeepers, teamOf });
	const mvpPlaying = $derived(mvpId !== '' && playingIds.has(Number(mvpId)));
	const sameDay = $derived(
		props.existingDays.find((day) => day.date === date && day.id !== props.matchday?.id) ?? null
	);
	const dateInRange = $derived(date >= MIN_DATE && date <= maxDate);

	const freePresets = $derived.by(() => {
		const taken = new Set(teams.map((team) => teamName(tidyName(team.name))));
		return TEAM_COLORS.map(colorName).filter((preset) => !taken.has(preset));
	});

	/** @param {number} index */
	function teamLabel(index) {
		return teamName(tidyName(teams[index]?.name ?? '')) || `#${index + 1}`;
	}

	/** @param {number} index */
	function tidyTeamName(index) {
		if (teams[index]) teams[index].name = tidyName(teams[index].name);
	}

	function openPicker() {
		picker = newPicker(teams.map((team) => team.playerIds));
	}

	/** @param {number[][]} picked */
	async function applyPicked(picked) {
		if (
			matches.length &&
			!(await confirm({
				title: t('picker.replaceTitle'),
				description: t('picker.replaceBody'),
				confirmLabel: t('picker.apply')
			}))
		) {
			return;
		}
		teams = teams.map((team, index) => ({ ...team, playerIds: picked[index] ?? [] }));
		reconcileKeepers();
		picker = null;
		activeTeam = 0;
		editingGoal = null;
		editingLineup = null;
	}

	function addTeam() {
		const name = freePresets[Math.floor(Math.random() * freePresets.length)] ?? '';
		const fixedBefore = fixedKeepers;
		teams = [...teams, { key: nextTeamKey(), name, color: '', playerIds: [], goalkeeperId: null }];
		activeTeam = teams.length - 1;
		if (balanceKeepers()) keepersChanged(fixedBefore);
	}

	/** @param {number} index */
	async function removeTeam(index) {
		const played = matches.filter((m) => m.home === index || m.away === index).length;
		if (
			played &&
			!(await confirm({
				title: t('day.removeTeamTitle', { name: teamLabel(index) }),
				description: t('day.removeTeamBody', { count: played }),
				confirmLabel: t('common.remove'),
				danger: true
			}))
		) {
			return;
		}
		const removedKeeper = teams[index]?.goalkeeperId ?? null;
		const firstGone = matches.findIndex((m) => m.home === index || m.away === index);
		teams = teams.filter((_, i) => i !== index);
		/** @param {number} team */
		const shift = (team) => (team > index ? team - 1 : team);
		matches = matches
			.filter((m) => m.home !== index && m.away !== index)
			.map((m) => ({
				...m,
				home: shift(m.home),
				away: shift(m.away),
				lineupChanges: m.lineupChanges
					.filter((c) => c.team !== index)
					.map((c) => ({ ...c, team: shift(c.team) }))
			}));
		if (removedKeeper !== null) keeperIds = keeperIds.filter((id) => id !== removedKeeper);
		if (firstGone !== -1) repropagate(firstGone);
		const fixedBefore = fixedKeepers;
		if (balanceKeepers()) keepersChanged(fixedBefore);
		if (activeTeam >= teams.length) activeTeam = Math.max(0, teams.length - 1);
		openMatches = [];
		editingGoal = null;
		editingLineup = null;
	}

	/**
	 * @param {number} from
	 * @param {number} to
	 */
	function moveTeam(from, to) {
		if (from === to || to < 0 || to >= teams.length) return;
		const order = teams.map((_, index) => index);
		order.splice(to, 0, ...order.splice(from, 1));
		const position = new Map(order.map((previous, index) => [previous, index]));
		teams = order.map((previous) => teams[previous]);
		matches = matches.map((m) => ({
			...m,
			home: position.get(m.home) ?? m.home,
			away: position.get(m.away) ?? m.away,
			lineupChanges: m.lineupChanges.map((c) => ({ ...c, team: position.get(c.team) ?? c.team }))
		}));
		activeTeam = position.get(activeTeam) ?? activeTeam;
	}

	/** @param {number} playerId */
	function togglePlayer(playerId) {
		const current = assigned.get(playerId);
		editingGoal = null;
		if (keeperIds.includes(playerId)) {
			const fixedBefore = fixedKeepers;
			autoFixed = autoFixed.filter((id) => id !== playerId);
			if (current === activeTeam) makeRotating(playerId);
			else makeFixed(playerId, activeTeam);
			keepersChanged(fixedBefore);
			return;
		}
		teams = teams.map((team, index) => {
			if (index === current) {
				return { ...team, playerIds: team.playerIds.filter((id) => id !== playerId) };
			}
			if (index === activeTeam && current !== activeTeam) {
				return { ...team, playerIds: [...team.playerIds, playerId] };
			}
			return team;
		});
	}

	/** @param {number} home @param {number} away */
	function addMatch(home, away) {
		matches = [
			...matches,
			{ home, away, homeScore: 0, awayScore: 0, goals: [], lineupChanges: [] }
		];
		repropagate(matches.length - 1);
		openMatches = [matches.length - 1];
		editingGoal = null;
		editingLineup = null;
	}

	/** @param {number} index */
	function isOpen(index) {
		return openMatches.includes(index);
	}

	/** @param {number} index */
	function toggleMatch(index) {
		openMatches = openMatches.includes(index)
			? openMatches.filter((i) => i !== index)
			: [...openMatches, index];
		if (editingGoal?.match === index) editingGoal = null;
		if (editingLineup === index) editingLineup = null;
	}

	/** @param {number} index */
	async function removeMatch(index) {
		const match = matches[index];
		const recorded =
			Number(match.homeScore) > 0 ||
			Number(match.awayScore) > 0 ||
			match.goals.length > 0 ||
			match.lineupChanges.length > 0;
		if (
			recorded &&
			!(await confirm({
				title: t('day.removeMatchTitle', { n: index + 1 }),
				description: `${teamLabel(match.home)} ${match.homeScore} x ${match.awayScore} ${teamLabel(match.away)}`,
				confirmLabel: t('common.remove'),
				danger: true
			}))
		) {
			return;
		}
		matches = matches.filter((_, i) => i !== index);
		repropagate(index);
		openMatches = openMatches.filter((i) => i !== index).map((i) => (i > index ? i - 1 : i));
		editingGoal = null;
		editingLineup = null;
	}

	/** @param {number} from */
	function repropagate(from) {
		matches = propagateGoalkeepers(matches, from, keeperSetup);
		autoRotation ||= !anyGoalkeeper(matches);
	}

	function refreshKeepers() {
		matches = refreshGoalkeepers(matches, keeperSetup);
		autoRotation ||= !anyGoalkeeper(matches);
	}

	/** @param {(number|null)[]} fixedBefore */
	function settleKeepers(fixedBefore) {
		const from = matches.findIndex((m) =>
			[m.home, m.away].some((team) => fixedKeepers[team] !== fixedBefore[team])
		);
		refreshKeepers();
		if (from !== -1) repropagate(from);
	}

	function toggleKeeperPicking() {
		pickingKeepers = !pickingKeepers;
		showAllKeepers = false;
	}

	function keeperCounts() {
		return `${keeperIds.length}:${teams.length}`;
	}

	function balanceKeepers(keeperAddedOrRemoved = false) {
		autoRotation ||= !anyGoalkeeper(matches);
		autoFixed = autoFixed.filter((id) => fixedKeepers.includes(id));
		if (!keeperAddedOrRemoved && keeperCounts() === balancedCounts) return false;
		balancedCounts = keeperCounts();
		if (keeperIds.length < teams.length) {
			const reverted = autoFixed;
			for (const id of reverted) releaseAutoFixed(id);
			autoFixed = [];
			return reverted.length > 0;
		}
		if (keeperIds.length > teams.length || !autoRotation || loadedWithKeepers) return false;
		const open = teams.flatMap((team, index) => (team.goalkeeperId === null ? [index] : []));
		const fixing = rotatingKeepers.filter((id) => !assigned.has(id)).slice(0, open.length);
		fixing.forEach((id, index) => makeFixed(id, open[index]));
		autoFixed = [...autoFixed, ...fixing];
		return fixing.length > 0;
	}

	/** @param {(number|null)[]} fixedBefore */
	function keepersChanged(fixedBefore) {
		balanceKeepers();
		autoRotation ||= !anyGoalkeeper(matches);
		if (autoRotation) repropagate(0);
		else settleKeepers(fixedBefore);
	}

	/** @param {number} matchIndex @param {'home'|'away'} side @param {number} team */
	function setMatchTeam(matchIndex, side, team) {
		const match = matches[matchIndex];
		match[side] = team;
		if (match.home !== match.away) repropagate(matchIndex);
	}

	/** @param {number} playerId @param {number} team */
	function makeFixed(playerId, team) {
		const replaced = teams[team].goalkeeperId;
		const left = fixedKeepers.indexOf(playerId);
		const bumped =
			replaced !== null && replaced !== playerId && autoFixed.includes(replaced) ? replaced : null;
		teams = teams.map((t, index) => {
			if (index === team) {
				const kept = t.playerIds.filter((id) => id !== bumped);
				const playerIds = kept.includes(playerId) ? kept : [...kept, playerId];
				return { ...t, playerIds, goalkeeperId: playerId };
			}
			return {
				...t,
				playerIds: t.playerIds.filter((id) => id !== playerId),
				goalkeeperId: t.goalkeeperId === playerId ? null : t.goalkeeperId
			};
		});
		if (left !== -1 && left !== team) dropOutChanges(playerId, left);
		if (bumped !== null) {
			dropOutChanges(bumped, team);
			if (left !== -1 && left !== team) {
				const target = teams[left];
				teams[left] = { ...target, playerIds: [...target.playerIds, bumped], goalkeeperId: bumped };
			}
		} else if (replaced !== null && replaced !== playerId) {
			keeperIds = keeperIds.filter((id) => id !== replaced);
		}
	}

	/** @param {number} playerId */
	function releaseAutoFixed(playerId) {
		const team = fixedKeepers.indexOf(playerId);
		makeRotating(playerId);
		if (team !== -1) dropOutChanges(playerId, team);
	}

	/** @param {number} playerId @param {number} team */
	function dropOutChanges(playerId, team) {
		matches = matches.map((m) => ({
			...m,
			lineupChanges: m.lineupChanges.filter(
				(c) => c.kind !== 'out' || c.playerId !== playerId || c.team !== team
			)
		}));
	}

	/** @param {number} playerId */
	function makeRotating(playerId) {
		teams = teams.map((t) => ({
			...t,
			playerIds: t.playerIds.filter((id) => id !== playerId),
			goalkeeperId: t.goalkeeperId === playerId ? null : t.goalkeeperId
		}));
	}

	function reconcileKeepers() {
		const fixedBefore = fixedKeepers;
		teams = teams.map((t) => ({
			...t,
			goalkeeperId:
				t.goalkeeperId !== null && t.playerIds.includes(t.goalkeeperId) ? t.goalkeeperId : null
		}));
		keeperIds = keeperIds.filter((id) => {
			const team = assigned.get(id);
			if (!fixedBefore.includes(id) || team === undefined || teams[team].goalkeeperId === id) return true;
			if (teams[team].goalkeeperId !== null) return false;
			teams[team].goalkeeperId = id;
			return true;
		});
		autoFixed = autoFixed.filter((id) => fixedKeepers.indexOf(id) === fixedBefore.indexOf(id));
		balanceKeepers();
		settleKeepers(fixedBefore);
	}

	/** @param {number} playerId */
	function toggleKeeper(playerId) {
		if (keeperIds.includes(playerId)) {
			removeKeeper(playerId);
			return;
		}
		const fixedBefore = fixedKeepers;
		keeperIds = [...keeperIds, playerId];
		const team = assigned.get(playerId);
		if (team !== undefined) makeFixed(playerId, team);
		balanceKeepers(true);
		keepersChanged(fixedBefore);
	}

	/** @param {number} playerId */
	function removeKeeper(playerId) {
		const fixedBefore = fixedKeepers;
		if (autoFixed.includes(playerId)) releaseAutoFixed(playerId);
		keeperIds = keeperIds.filter((id) => id !== playerId);
		teams = teams.map((t) => (t.goalkeeperId === playerId ? { ...t, goalkeeperId: null } : t));
		balanceKeepers(true);
		keepersChanged(fixedBefore);
	}

	/** @param {number} playerId */
	function keeperMode(playerId) {
		const team = fixedKeepers.indexOf(playerId);
		return team === -1 ? 'rotating' : String(team);
	}

	/** @param {number} playerId @param {string|null} mode */
	function setKeeperMode(playerId, mode) {
		if (mode === null || mode === keeperMode(playerId)) return;
		const fixedBefore = fixedKeepers;
		autoFixed = autoFixed.filter((id) => id !== playerId);
		if (mode === 'rotating') makeRotating(playerId);
		else makeFixed(playerId, Number(mode));
		keepersChanged(fixedBefore);
	}

	/** @param {number} matchIndex @param {number} team @param {string|null} keeper */
	function setMatchKeeper(matchIndex, team, keeper) {
		matches = setGoalkeeper(
			matches,
			matchIndex,
			team,
			keeper === null ? null : Number(keeper),
			keeperSetup
		);
		autoRotation = !anyGoalkeeper(matches);
	}

	/** @param {number} matchIndex @param {'home'|'away'} side @param {number} delta */
	function bumpScore(matchIndex, side, delta) {
		const match = matches[matchIndex];
		if (delta < 0 && goalTally(match, teamOf)[side] >= scoreOf(match, side)) {
			const last = match.goals.findLastIndex((goal) => creditedSide(match, goal, teamOf) === side);
			if (last !== -1) {
				removeGoal(matchIndex, last);
				return;
			}
		}
		shiftScore(match, side, delta);
	}

	/** @param {number} matchIndex @param {number} playerId */
	function addGoal(matchIndex, playerId) {
		const match = matches[matchIndex];
		/** @type {GoalDraft} */
		const goal = { playerId, ownGoal: false, assistId: null };
		const side = creditedSide(match, goal, teamOf);
		if (side === null) return;
		moveGoalCredit(match, null, side, teamOf);
		match.goals = [...match.goals, goal];
		editingGoal = trackAssists ? { match: matchIndex, goal: match.goals.length - 1 } : null;
	}

	/** @param {number} matchIndex @param {number} goalIndex */
	function removeGoal(matchIndex, goalIndex) {
		const match = matches[matchIndex];
		moveGoalCredit(match, creditedSide(match, match.goals[goalIndex], teamOf), null, teamOf);
		match.goals = match.goals.filter((_, i) => i !== goalIndex);
		editingGoal = null;
	}

	/** @param {number} matchIndex @param {number} goalIndex */
	function toggleOwnGoal(matchIndex, goalIndex) {
		const match = matches[matchIndex];
		const goal = match.goals[goalIndex];
		const from = creditedSide(match, goal, teamOf);
		if (from) moveGoalCredit(match, from, from === 'home' ? 'away' : 'home', teamOf);
		goal.ownGoal = !goal.ownGoal;
		if (goal.ownGoal) goal.assistId = null;
	}

	/** @param {number} matchIndex @param {number} goalIndex @param {number|null} assistId */
	function setAssist(matchIndex, goalIndex, assistId) {
		const goal = matches[matchIndex].goals[goalIndex];
		goal.assistId = goal.assistId === assistId ? null : assistId;
		editingGoal = null;
	}

	/** @param {number} matchIndex @param {number} goalIndex */
	function openGoal(matchIndex, goalIndex) {
		editingGoal =
			editingGoal && editingGoal.match === matchIndex && editingGoal.goal === goalIndex
				? null
				: { match: matchIndex, goal: goalIndex };
	}

	/** @param {MatchDraft} match */
	function mismatched(match) {
		if (!trackScorers) return false;
		const tally = goalTally(match, teamOf);
		return tally.home !== match.homeScore || tally.away !== match.awayScore;
	}

	/** @param {MatchDraft} match @param {LineupChangeDraft} change */
	function lineupChangeValid(match, change) {
		if (change.team !== match.home && change.team !== match.away) return false;
		const team = assigned.get(change.playerId);
		if (change.kind === 'out') return team === change.team;
		if (change.kind === GOALKEEPER) return goalkeeperChangeValid(match, change, keeperSetup);
		return team !== match.home && team !== match.away;
	}

	/** @param {MatchDraft} match @param {number} playerId */
	function leftOut(match, playerId) {
		return match.lineupChanges.some((c) => c.playerId === playerId && c.kind === 'out');
	}

	/** @param {number} matchIndex */
	function openLineup(matchIndex) {
		completerPick = { home: null, away: null };
		replacedPick = { home: null, away: null };
		editingGoal = null;
		editingLineup = editingLineup === matchIndex ? null : matchIndex;
	}

	/** @param {number} matchIndex @param {LineupChangeDraft[]} changes */
	function putLineupChanges(matchIndex, changes) {
		const match = matches[matchIndex];
		const ids = new Set(changes.map((c) => c.playerId));
		match.lineupChanges = [...match.lineupChanges.filter((c) => !ids.has(c.playerId)), ...changes];
	}

	/** @param {number} matchIndex @param {number} playerId */
	function removeLineupChange(matchIndex, playerId) {
		const match = matches[matchIndex];
		match.lineupChanges = match.lineupChanges.filter((c) => c.playerId !== playerId);
		refreshKeepers();
	}

	/** @param {number} matchIndex @param {number} team @param {number} playerId */
	function toggleLeftOut(matchIndex, team, playerId) {
		if (leftOut(matches[matchIndex], playerId)) removeLineupChange(matchIndex, playerId);
		else putLineupChanges(matchIndex, [{ playerId, team, kind: 'out' }]);
		refreshKeepers();
	}

	/** @param {number} matchIndex @param {'home'|'away'} side */
	function addCompleter(matchIndex, side) {
		const match = matches[matchIndex];
		const completer = completerPick[side];
		if (completer === null) return;
		const team = side === 'home' ? match.home : match.away;
		/** @type {LineupChangeDraft[]} */
		const changes = [{ playerId: Number(completer), team, kind: 'in' }];
		const replaced = replacedPick[side];
		if (replaced !== null) changes.push({ playerId: Number(replaced), team, kind: 'out' });
		putLineupChanges(matchIndex, changes);
		refreshKeepers();
		completerPick[side] = null;
		replacedPick[side] = null;
	}

	/** @param {MatchDraft} match @param {GoalDraft} goal */
	function assistOffSide(match, goal) {
		return (
			!goal.ownGoal &&
			goal.assistId !== null &&
			matchTeamOf(match, goal.assistId, teamOf) !== matchTeamOf(match, goal.playerId, teamOf)
		);
	}

	/** @param {MatchDraft} match @param {GoalDraft} goal */
	function fixableAssist(match, goal) {
		return assistOffSide(match, goal) && creditedSide(match, goal, teamOf) !== null;
	}

	const problems = $derived.by(() => {
		/** @type {string[]} */
		const found = [];
		if (picker) found.push(t('picker.unfinished'));
		if (!dateInRange) found.push(t('day.dateOutOfRange'));
		if (sameDay) found.push(t('day.dateTaken', { date: formatMatchdayDate(sameDay.date) }));
		if (teams.length < 2) found.push(t('day.needTwoTeams'));
		if (teams.some((team) => !team.name.trim())) found.push(t('day.needTeamName'));
		const names = teams.map((team) => teamName(tidyName(team.name))).filter(Boolean);
		if (new Set(names).size !== names.length) found.push(t('day.duplicateTeamName'));
		if (matches.some((m) => m.home === m.away)) found.push(t('day.sameTeamTwice'));
		if (teams.length > MAX_TEAMS) found.push(t('day.tooManyTeams', { max: MAX_TEAMS }));
		if (teams.some((team) => team.playerIds.length > MAX_TEAM_PLAYERS)) {
			found.push(t('day.tooManyPlayers', { max: MAX_TEAM_PLAYERS }));
		}
		if (matches.some((m) => m.goals.length > m.homeScore + m.awayScore)) {
			found.push(t('day.tooManyGoals'));
		}
		for (const [index, match] of matches.entries()) {
			const ids = match.lineupChanges.map((c) => c.playerId);
			const twice = ids.find((id, at) => ids.indexOf(id) !== at);
			if (twice !== undefined) {
				found.push(
					t('day.duplicateChangeProblem', { n: index + 1, name: nameById.get(twice) ?? '?' })
				);
				break;
			}
		}
		for (const [index, match] of matches.entries()) {
			const stale = match.lineupChanges.find((c) => !lineupChangeValid(match, c));
			if (stale) {
				found.push(
					t(stale.kind === GOALKEEPER ? 'day.goalkeeperStaleProblem' : 'day.lineupStaleProblem', {
						n: index + 1,
						name: nameById.get(stale.playerId) ?? '?'
					})
				);
				break;
			}
		}
		for (const [index, match] of matches.entries()) {
			const stray = match.goals.find((goal) => creditedSide(match, goal, teamOf) === null);
			if (stray) {
				found.push(
					t(
						leftOut(match, stray.playerId)
							? 'day.goalLeftOutProblem'
							: 'day.goalOffMatchProblem',
						{ n: index + 1, name: nameById.get(stray.playerId) ?? '?' }
					)
				);
				break;
			}
		}
		for (const [index, match] of matches.entries()) {
			const stray = match.goals.find((goal) => assistOffSide(match, goal));
			if (stray?.assistId) {
				found.push(
					t('day.assistOffSideProblem', {
						n: index + 1,
						name: nameById.get(stray.assistId) ?? '?'
					})
				);
				break;
			}
		}
		return found;
	});

	const mismatchCount = $derived(matches.filter(mismatched).length);
	const canSave = $derived(!problems.length && matches.length > 0);

	const savedTeams = $derived.by(() => {
		const used = teams
			.map((_, index) => index)
			.filter(
				(index) =>
					teams[index].playerIds.length > 0 ||
					matches.some((m) => m.home === index || m.away === index)
			);
		return used.length >= 2 ? used : teams.map((_, index) => index);
	});

	function formState() {
		return {
			date,
			venueId,
			mvpId,
			notes,
			trackingLevel,
			teams: teams.map((team) => ({
				name: team.name,
				color: team.color,
				playerIds: [...team.playerIds],
				goalkeeperId: team.goalkeeperId
			})),
			keeperIds: [...keeperIds],
			matches: matches.map((m) => ({
				...m,
				goals: m.goals.map((g) => ({ ...g })),
				lineupChanges: m.lineupChanges.map((c) => ({ ...c }))
			})),
			picker
		};
	}

	/** @param {import('./formDraft.svelte.js').DraftState|null} s */
	function applyDraft(s) {
		if (!s) return;
		date = s.date;
		showDateInput = date !== today && date !== yesterday;
		venueId = s.venueId;
		mvpId = s.mvpId;
		notes = s.notes;
		trackingLevel = s.trackingLevel ?? trackingLevel;
		teams = s.teams.map((team) => ({
			key: nextTeamKey(),
			name: team.name,
			color: explicitTeamColor(team.color),
			playerIds: team.playerIds,
			goalkeeperId: team.goalkeeperId
		}));
		keeperIds = s.keeperIds;
		matches = s.matches.map((m) => ({
			...m,
			homeScore: clampScore(m.homeScore),
			awayScore: clampScore(m.awayScore)
		}));
		autoRotation = !anyGoalkeeper(matches);
		autoFixed = [];
		balancedCounts = keeperCounts();
		pickingKeepers = false;
		showAllKeepers = false;
		picker = restorePicker(s.picker, new Set(rosterPlayers.map((p) => p.id)), teams.length);
		activeTeam = 0;
		openMatches = matches.length ? [matches.length - 1] : [];
		editingGoal = null;
		editingLineup = null;
	}

	/** @returns {import('./types.js').MatchdayPayload} */
	function payload() {
		const position = new Map(savedTeams.map((teamIndex, index) => [teamIndex, index]));
		return {
			date,
			venue_id: venueId ? Number(venueId) : null,
			mvp_player_id: mvpPlaying ? Number(mvpId) : null,
			notes,
			tracking_level: trackingLevel,
			teams: savedTeams.map((index) => ({
				name: tidyName(teams[index].name),
				color: teams[index].color,
				player_ids: [...teams[index].playerIds],
				goalkeeper_id: teams[index].goalkeeperId
			})),
			matches: matches.map((m) => ({
				home_team_index: position.get(m.home) ?? m.home,
				away_team_index: position.get(m.away) ?? m.away,
				home_score: m.homeScore,
				away_score: m.awayScore,
				goals: m.goals.map((g) => ({
					player_id: g.playerId,
					own_goal: g.ownGoal,
					assist_player_id: g.ownGoal ? null : g.assistId
				})),
				lineup_changes: m.lineupChanges.map((c) => ({
					team_index: position.get(c.team) ?? c.team,
					player_id: c.playerId,
					kind: c.kind
				}))
			}))
		};
	}

	return {
		get date() {
			return date;
		},
		set date(value) {
			date = value;
		},
		get showDateInput() {
			return showDateInput;
		},
		set showDateInput(value) {
			showDateInput = value;
		},
		get venueId() {
			return venueId;
		},
		set venueId(value) {
			venueId = value;
		},
		get mvpId() {
			return mvpId;
		},
		set mvpId(value) {
			mvpId = value;
		},
		get notes() {
			return notes;
		},
		set notes(value) {
			notes = value;
		},
		get trackingLevel() {
			return trackingLevel;
		},
		set trackingLevel(value) {
			trackingLevel = value;
		},
		get players() {
			return players;
		},
		set players(value) {
			players = value;
		},
		get teams() {
			return teams;
		},
		set teams(value) {
			teams = value;
		},
		get matches() {
			return matches;
		},
		get keeperIds() {
			return keeperIds;
		},
		get showAllKeepers() {
			return showAllKeepers;
		},
		set showAllKeepers(value) {
			showAllKeepers = value;
		},
		get pickingKeepers() {
			return pickingKeepers;
		},
		get activeTeam() {
			return activeTeam;
		},
		set activeTeam(value) {
			activeTeam = value;
		},
		get editingGoal() {
			return editingGoal;
		},
		set editingGoal(value) {
			editingGoal = value;
		},
		get editingLineup() {
			return editingLineup;
		},
		set editingLineup(value) {
			editingLineup = value;
		},
		get completerPick() {
			return completerPick;
		},
		get replacedPick() {
			return replacedPick;
		},
		get picker() {
			return picker;
		},
		set picker(value) {
			picker = value;
		},
		get today() {
			return today;
		},
		get yesterday() {
			return yesterday;
		},
		get maxDate() {
			return maxDate;
		},
		get trackScorers() {
			return trackScorers;
		},
		get trackAssists() {
			return trackAssists;
		},
		get nameById() {
			return nameById;
		},
		get assigned() {
			return assigned;
		},
		get rosterPlayers() {
			return rosterPlayers;
		},
		get playingIds() {
			return playingIds;
		},
		get fixedKeepers() {
			return fixedKeepers;
		},
		get rotatingKeepers() {
			return rotatingKeepers;
		},
		get keeperSetup() {
			return keeperSetup;
		},
		get mvpPlaying() {
			return mvpPlaying;
		},
		get sameDay() {
			return sameDay;
		},
		get dateInRange() {
			return dateInRange;
		},
		get problems() {
			return problems;
		},
		get mismatchCount() {
			return mismatchCount;
		},
		get canSave() {
			return canSave;
		},
		refreshNow,
		teamOf,
		teamLabel,
		tidyTeamName,
		openPicker,
		applyPicked,
		addTeam,
		removeTeam,
		moveTeam,
		togglePlayer,
		addMatch,
		isOpen,
		toggleMatch,
		removeMatch,
		toggleKeeperPicking,
		toggleKeeper,
		removeKeeper,
		keeperMode,
		setKeeperMode,
		setMatchKeeper,
		setMatchTeam,
		bumpScore,
		addGoal,
		removeGoal,
		toggleOwnGoal,
		setAssist,
		openGoal,
		mismatched,
		lineupChangeValid,
		leftOut,
		openLineup,
		removeLineupChange,
		toggleLeftOut,
		addCompleter,
		fixableAssist,
		formState,
		applyDraft,
		payload
	};
}
