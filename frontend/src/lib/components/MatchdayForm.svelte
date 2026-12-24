<script>
	import { onMount, tick } from 'svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { sortable } from '@viniaraujo68/plinth/attachments';
	import {
		Combobox,
		DragHandle,
		Dropdown,
		SegmentedControl,
		Select
	} from '@viniaraujo68/plinth/components';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { formatMatchdayDate } from '$lib/format.svelte.js';
	import { post, errorMessage } from '$lib/http.js';
	import { registerLeaveGuard } from '$lib/leaveGuard.js';
	import { auth } from '$lib/stores/auth.svelte.js';
	import { i18n, localeTag, t, teamName } from '$lib/i18n.svelte.js';
	import {
		GOALKEEPER,
		anyGoalkeeper,
		fixedKeeperPlays,
		goalkeeperChangeValid,
		goalkeeperOf,
		keeperAvailable,
		propagateGoalkeepers,
		refreshGoalkeepers,
		rotatingSides,
		setGoalkeeper
	} from '$lib/goalkeepers.js';
	import { GOALKEEPER_POSITION } from '$lib/positions.js';
	import { trackingLevelOptions } from '$lib/tracking.svelte.js';
	import { nextMatch } from '$lib/rotation.js';
	import { explicitTeamColor } from '$lib/teamColor.js';
	import {
		clampScore,
		creditedSide,
		goalTally,
		matchTeamOf,
		moveGoalCredit,
		scoreOf,
		setScore,
		shiftScore
	} from '$lib/matchDraft.js';
	import { createFormDraft, draftDate, draftKey } from '$lib/formDraft.svelte.js';
	import GoalMark from './GoalMark.svelte';
	import Icon from './Icon.svelte';
	import PlayerChipPicker from './PlayerChipPicker.svelte';
	import SaveBar from './SaveBar.svelte';
	import TeamCrest from './TeamCrest.svelte';
	import TeamPicker, { newPicker, restorePicker } from './TeamPicker.svelte';

	/**
	 * @type {{
	 *   groupId: number|string,
	 *   catalogs: { players: import('$lib/types.js').Player[], venues: import('$lib/types.js').Named[] },
	 *   matchday?: import('$lib/types.js').Matchday|null,
	 *   lastMatchday?: import('$lib/types.js').Matchday|null,
	 *   existingDays?: { id: number, date: string }[],
	 *   editing?: boolean,
	 *   saving?: boolean,
	 *   defaultTrackingLevel?: import('$lib/types.js').TrackingLevel,
	 *   defaultVenueId?: number|null,
	 *   onsubmit: (payload: import('$lib/types.js').MatchdayPayload) => unknown,
	 *   oncancel: () => void
	 * }}
	 */
	let {
		groupId,
		catalogs,
		matchday = null,
		lastMatchday = null,
		existingDays = [],
		editing = false,
		saving = false,
		defaultTrackingLevel = 'scorers',
		defaultVenueId = null,
		onsubmit,
		oncancel
	} = $props();

	const DEFAULT_TEAM_COLORS = ['black', 'white', 'red'];
	const TEAM_COLORS = [...DEFAULT_TEAM_COLORS, 'blue', 'green', 'yellow', 'gray'];
	const MAX_TEAMS = 20;
	const MAX_TEAM_PLAYERS = 40;
	const MAX_NOTES_LENGTH = 2000;
	const MIN_DATE = '2000-01-01';

	/** @param {string} color */
	function colorName(color) {
		return t(`teamColor.${color}`);
	}

	/** @param {string} value */
	function tidyName(value) {
		return value.replace(/\s+/g, ' ').trim().toLowerCase();
	}

	/** @param {Date} d */
	function ymd(d) {
		return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
			d.getDate()
		).padStart(2, '0')}`;
	}
	let now = $state(new Date());
	function refreshNow() {
		now = new Date();
	}
	const today = $derived(ymd(now));
	const yesterday = $derived(ymd(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)));
	const maxDate = $derived(ymd(new Date(now.getFullYear() + 1, now.getMonth(), now.getDate())));

	/**
	 * @typedef {{ key: number, name: string, color: string, playerIds: number[],
	 *   goalkeeperId: number|null }} TeamDraft
	 */
	/** @typedef {import('$lib/matchDraft.js').GoalDraft} GoalDraft */
	/** @typedef {import('$lib/matchDraft.js').MatchDraft} MatchDraft */
	/** @typedef {import('$lib/matchDraft.js').LineupChangeDraft} LineupChangeDraft */

	let teamKeys = 0;
	const nextTeamKey = () => ++teamKeys;

	/** @returns {TeamDraft[]} */
	function seedTeams() {
		if (matchday) {
			return matchday.standings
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
		if (!matchday) return [];
		const order = matchday.standings
			.slice()
			.sort((a, b) => a.team_id - b.team_id)
			.map((s) => s.team_id);
		return matchday.matches.map((m) => ({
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
	let date = $state(matchday?.date ?? today);
	// svelte-ignore state_referenced_locally
	let showDateInput = $state(
		!!matchday?.date && matchday.date !== today && matchday.date !== yesterday
	);
	// svelte-ignore state_referenced_locally
	let venues = $state([...catalogs.venues]);
	// svelte-ignore state_referenced_locally
	let venueId = $state(
		/** @type {string} */ (
			matchday
				? String(matchday.venue_id ?? '')
				: String(defaultVenueId ?? lastMatchday?.venue_id ?? '')
		)
	);
	let newVenue = $state('');
	let addingVenue = $state(false);
	let showNewVenue = $state(false);

	// svelte-ignore state_referenced_locally
	let players = $state([...catalogs.players]);
	let query = $state('');
	let addingPlayer = $state(false);

	let teams = $state(seedTeams());
	let matches = $state(seedMatches());
	// svelte-ignore state_referenced_locally
	let keeperIds = $state(seedKeepers(teams, matches));
	let keeperQuery = $state('');
	let showAllKeepers = $state(false);
	let pickingKeepers = $state(false);
	// svelte-ignore state_referenced_locally
	let autoRotation = !anyGoalkeeper(matches);
	/** @type {number[]} */
	let autoFixed = [];
	let balancedCounts = keeperCounts();
	// svelte-ignore state_referenced_locally
	const loadedWithKeepers = keeperIds.length > 0;
	// svelte-ignore state_referenced_locally
	let mvpId = $state(/** @type {string} */ (String(matchday?.mvp_player_id ?? '')));
	// svelte-ignore state_referenced_locally
	let notes = $state(matchday?.notes ?? '');
	// svelte-ignore state_referenced_locally
	let trackingLevel = $state(matchday?.tracking_level ?? defaultTrackingLevel);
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
	/** @type {Record<number, Dropdown|undefined>} */
	const matchMenus = {};
	let formError = $state('');
	let submitting = $state(false);
	let picker = $state(
		/** @type {import('./TeamPicker.svelte').PickerState|null} */ (null)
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
	/** @param {import('$lib/types.js').Player} player */
	const playsInGoal = (player) => player.positions.includes(GOALKEEPER_POSITION);
	const anyPlaysInGoal = $derived(rosterPlayers.some(playsInGoal));
	const keeperCandidates = $derived(
		showAllKeepers || keeperQuery || !anyPlaysInGoal
			? rosterPlayers
			: rosterPlayers.filter((p) => playsInGoal(p) || keeperIds.includes(p.id))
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

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const keeperModeOptions = $derived([
		{ value: 'rotating', label: t('day.goalkeeperRotating') },
		...teams.map((_, index) => ({
			value: String(index),
			label: t('day.goalkeeperFixedOf', { team: teamLabel(index) })
		}))
	]);

	/** @param {MatchDraft} match */
	function keeperOptions(match) {
		return rotatingKeepers
			.filter((id) => keeperAvailable(match, id, keeperSetup))
			.map((id) => ({ value: String(id), label: nameById.get(id) ?? '?' }));
	}
	const mvpPlaying = $derived(mvpId !== '' && playingIds.has(Number(mvpId)));
	const sameDay = $derived(
		existingDays.find((day) => day.date === date && day.id !== matchday?.id) ?? null
	);
	const dateInRange = $derived(date >= MIN_DATE && date <= maxDate);

	const freePresets = $derived.by(() => {
		const taken = new Set(teams.map((team) => teamName(tidyName(team.name))));
		return TEAM_COLORS.map(colorName).filter((preset) => !taken.has(preset));
	});

	const upcoming = $derived(nextMatch(teams.length, matches));
	const upcomingPairs = $derived(
		upcoming
			? upcoming.stayers.flatMap((home) => upcoming.challengers.map((away) => ({ home, away })))
			: []
	);

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const venueOptions = $derived(venues.map((v) => ({ value: String(v.id), label: v.name })));

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const mvpOptions = $derived(
		[...playingIds]
			.map((id) => ({ value: String(id), label: nameById.get(id) ?? '?' }))
			.sort((a, b) => a.label.localeCompare(b.label, localeTag()))
	);

	/** @param {number} index */
	function teamLabel(index) {
		return teamName(tidyName(teams[index]?.name ?? '')) || `#${index + 1}`;
	}

	/** @param {number} index */
	function tidyTeamName(index) {
		if (teams[index]) teams[index].name = tidyName(teams[index].name);
	}

	/** @param {number} index */
	function pickerTeam(index) {
		return { name: teamLabel(index), color: teams[index]?.color ?? '' };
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

	/** @param {string} value */
	function pickDate(value) {
		date = value;
		showDateInput = false;
	}

	const dateChoice = $derived(
		showDateInput ? 'other' : date === today ? 'today' : date === yesterday ? 'yesterday' : 'other'
	);

	/** @param {string} choice */
	function pickDateChoice(choice) {
		if (choice === 'today') pickDate(today);
		else if (choice === 'yesterday') pickDate(yesterday);
		else showDateInput = true;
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
	async function addMatch(home, away) {
		matches = [
			...matches,
			{ home, away, homeScore: 0, awayScore: 0, goals: [], lineupChanges: [] }
		];
		repropagate(matches.length - 1);
		openMatches = [matches.length - 1];
		editingGoal = null;
		editingLineup = null;
		await tick();
		document
			.getElementById(`match-${matches.length - 1}`)
			?.scrollIntoView({ behavior: 'smooth', block: 'start' });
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

	/** @param {number} team */
	function fixedKeeperName(team) {
		const keeper = fixedKeepers[team];
		return keeper == null ? '?' : (nameById.get(keeper) ?? '?');
	}

	/** @param {MatchDraft} match */
	function showsKeepers(match) {
		return rotatingKeepers.length > 0 && rotatingSides(match, keeperSetup).length > 0;
	}

	/** @param {MatchDraft} match @param {number} index */
	function keeperRow(match, index) {
		return index === 0 && showsKeepers(match);
	}

	/** @param {MatchDraft} match @param {number} index */
	function chipChanges(match, index) {
		if (!keeperRow(match, index)) return match.lineupChanges;
		return match.lineupChanges.filter((c) => c.kind !== GOALKEEPER);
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

	/** @param {MatchDraft} match @param {'home'|'away'} side @param {HTMLInputElement} input @param {boolean} commit */
	function typeScore(match, side, input, commit) {
		if (input.value !== '') setScore(match, side, Number(input.value));
		if (commit) input.value = String(scoreOf(match, side));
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

	/** @param {MatchDraft} match @param {GoalDraft} goal */
	function assistOptions(match, goal) {
		const team = matchTeamOf(match, goal.playerId, teamOf);
		if (team === undefined) return [];
		return sidePlayers(match, team).filter((player) => player.id !== goal.playerId);
	}

	/** @param {MatchDraft} match */
	function mismatched(match) {
		if (!trackScorers) return false;
		const tally = goalTally(match, teamOf);
		return tally.home !== match.homeScore || tally.away !== match.awayScore;
	}

	/** @param {number[]} ids */
	function namedPlayers(ids) {
		return ids
			.map((id) => ({ id, name: nameById.get(id) ?? '?' }))
			.sort((a, b) => a.name.localeCompare(b.name, localeTag()));
	}

	/** @param {number} team */
	function teamPlayers(team) {
		return namedPlayers(teams[team]?.playerIds ?? []);
	}

	/** @param {MatchDraft} match @param {number} team */
	function sidePlayers(match, team) {
		return namedPlayers([
			...(teams[team]?.playerIds ?? []).filter((id) => !leftOut(match, id)),
			...match.lineupChanges
				.filter((c) => c.kind !== 'out' && c.team === team)
				.map((c) => c.playerId)
		]);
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

	/** @param {LineupChangeDraft} change */
	function lineupChangeLabel(change) {
		const name = nameById.get(change.playerId) ?? '?';
		if (change.kind === GOALKEEPER) return name;
		return `${change.kind === 'in' ? '+' : '−'}${name}`;
	}

	/** @param {LineupChangeDraft} change */
	function lineupChangeTitle(change) {
		const name = nameById.get(change.playerId) ?? '?';
		if (change.kind === GOALKEEPER) return t('day.keptGoal', { name });
		return t(change.kind === 'in' ? 'day.completedTeam' : 'day.satOut', { name });
	}

	/** @param {LineupChangeDraft} change */
	function staleLabel(change) {
		const name = nameById.get(change.playerId) ?? '?';
		return t(change.kind === GOALKEEPER ? 'day.goalkeeperStale' : 'day.lineupStale', { name });
	}

	/** @param {MatchDraft} match */
	function completerOptions(match) {
		const changed = new Set(match.lineupChanges.map((c) => c.playerId));
		return rosterPlayers
			.filter((p) => !changed.has(p.id))
			.map((p) => ({ player: p, team: assigned.get(p.id) }))
			.filter(({ team }) => team !== match.home && team !== match.away)
			.sort(
				(a, b) =>
					Number(a.team === undefined) - Number(b.team === undefined) ||
					a.player.name.localeCompare(b.player.name, localeTag())
			)
			.map(({ player, team }) => ({
				value: String(player.id),
				label:
					team === undefined
						? player.name
						: t('common.withNote', { label: player.name, note: teamLabel(team) })
			}));
	}

	/** @param {MatchDraft} match @param {number} team */
	function replacedOptions(match, team) {
		return teamPlayers(team)
			.filter((player) => !leftOut(match, player.id))
			.map((player) => ({ value: String(player.id), label: player.name }));
	}

	/** @param {number} matchIndex */
	function openLineup(matchIndex) {
		matchMenus[matchIndex]?.close();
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

	/** @param {MatchDraft} match @param {number} playerId */
	function goalsBy(match, playerId) {
		return match.goals.filter((g) => g.playerId === playerId).length;
	}

	/** @param {string} typed @param {(created: import('$lib/types.js').Player) => void} use */
	async function createPlayer(typed, use) {
		const name = typed.trim();
		if (!name || addingPlayer) return;
		addingPlayer = true;
		try {
			const created = await post(`/groups/${groupId}/players`, { name });
			players = [...players, created].sort((a, b) => a.name.localeCompare(b.name, localeTag()));
			use(created);
		} catch (e) {
			toast.error(errorMessage(e));
		} finally {
			addingPlayer = false;
		}
	}

	function addPlayer() {
		return createPlayer(query, (created) => {
			query = '';
			if (!assigned.has(created.id)) togglePlayer(created.id);
		});
	}

	function addKeeperPlayer() {
		return createPlayer(keeperQuery, (created) => {
			keeperQuery = '';
			if (!keeperIds.includes(created.id)) toggleKeeper(created.id);
		});
	}

	async function addVenue() {
		const name = newVenue.trim();
		if (!name) return;
		addingVenue = true;
		try {
			const created = await post(`/groups/${groupId}/venues`, { name });
			venues = [...venues, created].sort((a, b) => a.name.localeCompare(b.name, localeTag()));
			venueId = String(created.id);
			newVenue = '';
			showNewVenue = false;
		} catch (e) {
			toast.error(errorMessage(e));
		} finally {
			addingVenue = false;
		}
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

	// svelte-ignore state_referenced_locally
	const draft = createFormDraft(draftKey(groupId, editing ? matchday?.id : null));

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

	const stateJson = $derived(JSON.stringify(formState()));
	let pristineJson = $state(JSON.stringify(formState()));
	let formLocale = i18n.locale;

	$effect(() => {
		const locale = i18n.locale;
		if (locale === formLocale) return;
		formLocale = locale;
		if (editing) return;
		teams = teams.map((team) => ({ ...team, name: teamName(team.name) }));
		const pristine = JSON.parse(pristineJson);
		pristine.teams = pristine.teams.map((/** @type {TeamDraft} */ team) => ({
			...team,
			name: teamName(team.name)
		}));
		pristineJson = JSON.stringify(pristine);
	});
	const dirty = $derived(stateJson !== pristineJson);

	/** @param {import('$lib/formDraft.svelte.js').DraftState|null} s */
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

	const restoreDraft = () => applyDraft(draft.take(date));

	let leaveConfirmed = false;

	$effect(() => {
		const json = stateJson;
		if (!dirty || submitting || draft.elsewhere) return;
		const timer = setTimeout(() => {
			if (!leaveConfirmed) draft.save(json);
		}, 500);
		return () => clearTimeout(timer);
	});

	function discardDraft() {
		draft.discard();
		if (dirty) draft.save(stateJson);
	}

	async function confirmDiscard() {
		if (leaveConfirmed || !dirty || submitting) return true;
		const leave = await confirm({
			title: t('day.leaveTitle'),
			description: t('day.leaveBody'),
			confirmLabel: t('day.leaveAction'),
			danger: true
		});
		if (!leave) return false;
		leaveConfirmed = true;
		draft.clear();
		return true;
	}

	onMount(() => registerLeaveGuard(confirmDiscard));

	/** @param {import('@sveltejs/kit').BeforeNavigate} nav */
	async function confirmLeave(nav) {
		if (!(await confirmDiscard())) return;
		if (nav.type === 'popstate' && nav.delta) history.go(nav.delta);
		else if (nav.to) await goto(nav.to.url);
	}

	beforeNavigate((nav) => {
		if (leaveConfirmed || !dirty || nav.willUnload) return;
		if (auth.sessionEnded) {
			draft.save(stateJson);
			return;
		}
		if (submitting) return;
		nav.cancel();
		void confirmLeave(nav);
	});

	function onPageHide() {
		if (dirty && !submitting && !leaveConfirmed) draft.save(stateJson);
	}

	function onVisibilityChange() {
		if (document.visibilityState === 'visible') refreshNow();
	}

	/** @param {KeyboardEvent} ev */
	function addVenueOnEnter(ev) {
		if (ev.key === 'Enter' && newVenue.trim() && !addingVenue) addVenue();
	}

	async function save() {
		formError = '';
		if (!canSave) {
			formError = problems[0] ?? t('day.needMatch');
			return;
		}
		draft.save(stateJson);
		submitting = true;
		const position = new Map(savedTeams.map((teamIndex, index) => [teamIndex, index]));
		const payload = {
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
		const ok = await onsubmit(payload);
		if (ok === false) {
			submitting = false;
			return;
		}
		draft.clear();
	}
</script>

<svelte:window onpagehide={onPageHide} onfocus={refreshNow} onstorage={draft.watch} />

{#snippet scoreStepper(
	/** @type {number} */ index,
	/** @type {MatchDraft} */ match,
	/** @type {'home'|'away'} */ side
)}
	<div class="stepper {side}-score">
		<button type="button" class="stepbtn" aria-label="-" onclick={() => bumpScore(index, side, -1)}
			>−</button
		>
		<input
			class="scoreinput"
			type="number"
			min="0"
			max="99"
			inputmode="numeric"
			value={scoreOf(match, side)}
			oninput={(event) => typeScore(match, side, event.currentTarget, false)}
			onchange={(event) => typeScore(match, side, event.currentTarget, true)}
			aria-label={t(side === 'home' ? 'standings.goalsFor' : 'standings.goalsAgainst')}
		/>
		<button type="button" class="stepbtn" aria-label="+" onclick={() => bumpScore(index, side, 1)}
			>+</button
		>
	</div>
{/snippet}
{#snippet keeperPick(
	/** @type {number} */ index,
	/** @type {MatchDraft} */ match,
	/** @type {number} */ team
)}
	{@const keeper = goalkeeperOf(match, team)}
	<span class="gkpick">
		<Icon name="glove" class="size-4 shrink-0 text-[var(--ink-muted)]" />
		{#if fixedKeeperPlays(match, team, keeperSetup)}
			<span class="gkfixed">{t('day.goalkeeperFixedNote', { name: fixedKeeperName(team) })}</span>
		{:else}
			<Select
				options={keeperOptions(match)}
				value={keeper === null ? null : String(keeper)}
				placeholder={t('day.noGoalkeeper')}
				clearable={keeper !== null}
				clearLabel={t('common.remove')}
				aria-label={t('day.goalkeeperOf', { team: teamLabel(team) })}
				onchange={(value) => setMatchKeeper(index, team, value)}
				class="min-w-0 flex-1"
			/>
		{/if}
	</span>
{/snippet}
<svelte:document onvisibilitychange={onVisibilityChange} />

<form class="sheet" onsubmit={(ev) => ev.preventDefault()}>
	{#if draft.prompt}
		<div class="alert alert-soft alert-warning draft">
			<span>{t('day.draftFound', { date: draftDate(draft.prompt.savedAt) })}</span>
			<span class="flex items-center gap-2">
				<button type="button" class="btn btn-sm" onclick={restoreDraft}>
					{t('day.draftRestore')}
				</button>
				<button type="button" class="btn btn-sm" onclick={discardDraft}>
					{t('day.draftDiscard')}
				</button>
			</span>
		</div>
	{/if}
	{#if draft.elsewhere}
		<div class="alert alert-soft alert-warning draft">
			<span>{t('day.draftElsewhere')}</span>
			<button type="button" class="btn btn-sm" onclick={() => draft.claim(stateJson)}>
				{t('day.draftClaim')}
			</button>
		</div>
	{/if}

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="when-where">
			<div class="block">
				<span class="blabel" id="date-label">{t('day.date')}</span>
				<SegmentedControl
					options={[
						{ id: 'today', label: t('day.today') },
						{ id: 'yesterday', label: t('day.yesterday') },
						{ id: 'other', label: t('day.otherDate') }
					]}
					value={dateChoice}
					label={t('day.date')}
					onchange={pickDateChoice}
				/>
				{#if showDateInput}
					<input
						class="input mt-2 w-full"
						type="date"
						aria-label={t('day.date')}
						min={MIN_DATE}
						max={maxDate}
						bind:value={date}
						required
					/>
				{/if}
				{#if sameDay}
					<p class="mwarn">
						{t('day.dateTaken', { date: formatMatchdayDate(sameDay.date) })}
						<a class="link" href={`/groups/${groupId}/matchdays/new?edit=${sameDay.id}`}>
							{t('day.editSameDay')}
						</a>
					</p>
				{:else if !dateInRange}
					<p class="mwarn">{t('day.dateOutOfRange')}</p>
				{/if}
			</div>

			<div class="block">
				<span class="blabel" id="venue-label">{t('day.venue')}</span>
				<div class="venue-row">
					<Select
						options={venueOptions}
						bind:value={() => venueId, (value) => (venueId = value ?? '')}
						placeholder={t('day.noVenue')}
						clearable={venueId !== ''}
						clearLabel={t('common.remove')}
						aria-labelledby="venue-label"
						class="min-w-0 flex-1"
					/>
					<button type="button" class="btn btn-sm" onclick={() => (showNewVenue = !showNewVenue)}>
						{t('day.addVenue')}
					</button>
				</div>
				{#if showNewVenue}
					<div class="venue-row mt-2">
						<input
							class="input min-w-0 flex-1"
							placeholder={t('day.venuePlaceholder')}
							bind:value={newVenue}
							onkeydown={addVenueOnEnter}
						/>
						<button
							type="button"
							class="btn btn-sm btn-primary"
							disabled={addingVenue || !newVenue.trim()}
							onclick={addVenue}
						>
							{t('common.add')}
						</button>
					</div>
				{/if}
			</div>
		</div>

		<div class="block">
			<span class="blabel">{t('tracking.label')}</span>
			<SegmentedControl
				options={trackingLevelOptions()}
				value={trackingLevel}
				label={t('tracking.label')}
				onchange={(level) =>
					(trackingLevel = /** @type {import('$lib/types.js').TrackingLevel} */ (level))}
			/>
		</div>
	</section>

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="sec-head">
			<h2 class="stitle">{t('day.teams')}</h2>
			{#if !picker}
				<span class="flex items-center gap-2">
					{#if !editing}
						<button
							type="button"
							class="btn btn-sm btn-soft btn-primary"
							disabled={!!draft.prompt}
							onclick={openPicker}
						>
							{t('picker.open')}
						</button>
					{/if}
					<button
						type="button"
						class="btn btn-sm"
						disabled={teams.length >= MAX_TEAMS}
						onclick={addTeam}
					>
						{t('day.addTeam')}
					</button>
				</span>
			{/if}
		</div>

		{#if picker}
			<TeamPicker
				bind:picker
				{groupId}
				players={rosterPlayers}
				teamCount={teams.length}
				teamLook={pickerTeam}
				onapply={applyPicked}
				oncancel={() => (picker = null)}
			/>
		{:else}
			<div
				class="teamtabs"
				role="group"
				aria-label={t('day.teams')}
				{@attach sortable({ onmove: moveTeam })}
			>
				{#each teams as team, index (team.key)}
					<div class="teamtab" class:sel={activeTeam === index} data-sortable-item>
						{#if teams.length > 1}
							<DragHandle class="w-6" label={t('day.moveTeam', { name: teamLabel(index) })} />
						{/if}
						<button
							type="button"
							class="teamtab-pick"
							class:after-grip={teams.length > 1}
							aria-pressed={activeTeam === index}
							onclick={() => (activeTeam = index)}
						>
							<TeamCrest name={teamLabel(index)} color={team.color} />
							<span class="tname">{teamLabel(index)}</span>
							<span class="tcount">{team.playerIds.length}</span>
						</button>
						{#if teams.length > 2}
							<button
								type="button"
								class="teamtab-x hit-44"
								aria-label={t('day.removeTeam', { name: teamLabel(index) })}
								onclick={() => removeTeam(index)}
							>
								<Icon name="close" class="size-3" />
							</button>
						{/if}
					</div>
				{/each}
			</div>

			{#if teams[activeTeam]}
				<div class="block">
					<label class="blabel" for="team-name">{t('day.teamName')}</label>
					<input
						id="team-name"
						class="input w-full teamname"
						bind:value={teams[activeTeam].name}
						onblur={() => tidyTeamName(activeTeam)}
						maxlength="40"
						autocapitalize="none"
						autocomplete="off"
					/>
				</div>

				<div class="block">
					<label class="blabel" for="player-search">
						{t('day.roster')}
					</label>
					<PlayerChipPicker
						id="player-search"
						players={rosterPlayers}
						exactOnly={players}
						bind:query
						isOn={(id) => assigned.get(id) === activeTeam}
						takenBy={(id) => {
							const teamIndex = assigned.get(id);
							if (teamIndex === undefined) {
								return keeperIds.includes(id) ? t('day.goalkeeperTag') : null;
							}
							return teamIndex === activeTeam ? null : teamLabel(teamIndex);
						}}
						ontoggle={togglePlayer}
						placeholder={t('day.playerSearch')}
						emptyLabel={t('day.noPlayersYet')}
						createLabel={(name) => t('day.createPlayer', { name: tidyName(name) })}
						creating={addingPlayer}
						oncreate={addPlayer}
					>
						{#snippet after(/** @type {{ id: number, name: string }} */ player)}
							{#if teams[activeTeam]?.goalkeeperId === player.id}
								<span class="gkmark" title={t('day.fixedGoalkeeper', { name: player.name })}>
									<Icon name="glove" class="size-4" label={t('day.goalkeeper')} />
								</span>
							{/if}
						{/snippet}
					</PlayerChipPicker>
				</div>
			{/if}

			<div class="block">
				<div class="sec-head">
					<span class="blabel">{t('day.goalkeepers')}</span>
					<button
						type="button"
						class="btn btn-ghost btn-sm"
						aria-expanded={pickingKeepers}
						onclick={toggleKeeperPicking}
					>
						{#if pickingKeepers}
							{t('day.goalkeepersDone')}
						{:else}
							<Icon name="plus" class="size-4" />
							{t('day.addGoalkeepers')}
						{/if}
					</button>
				</div>
				{#if keeperIds.length}
					<ul class="keepers">
						{#each keeperIds as playerId (playerId)}
							{@const name = nameById.get(playerId) ?? '?'}
							<li class="keeper">
								<span class="kname">
									<Icon name="glove" class="size-4 shrink-0 text-[var(--ink-muted)]" />
									{name}
								</span>
								<Select
									options={keeperModeOptions}
									value={keeperMode(playerId)}
									aria-label={t('day.goalkeeperModeLabel', { name })}
									onchange={(mode) => setKeeperMode(playerId, mode)}
									class="min-w-0 flex-[0_1_16rem]"
								/>
								<button
									type="button"
									class="kx hit-44"
									aria-label={t('day.removeGoalkeeper', { name })}
									onclick={() => removeKeeper(playerId)}
								>
									<Icon name="close" class="size-3" />
								</button>
							</li>
						{/each}
					</ul>
				{/if}
				{#if pickingKeepers}
					<PlayerChipPicker
						id="keeper-search"
						players={keeperCandidates}
						exactOnly={players}
						bind:query={keeperQuery}
						isOn={(id) => keeperIds.includes(id)}
						takenBy={(id) => {
							const teamIndex = assigned.get(id);
							return teamIndex === undefined ? null : teamLabel(teamIndex);
						}}
						ontoggle={toggleKeeper}
						placeholder={t('day.goalkeeperSearch')}
						emptyLabel={t('day.noPlayersYet')}
						createLabel={(name) => t('day.createPlayer', { name: tidyName(name) })}
						creating={addingPlayer}
						oncreate={addKeeperPlayer}
					/>
					{#if anyPlaysInGoal && !keeperQuery}
						<button
							type="button"
							class="btn btn-ghost btn-sm self-start"
							onclick={() => (showAllKeepers = !showAllKeepers)}
						>
							{showAllKeepers ? t('day.goalkeeperOnlyKeepers') : t('day.goalkeeperShowAll')}
						</button>
					{/if}
				{/if}
			</div>
		{/if}
	</section>

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<h2 class="stitle">{t('day.matches')}</h2>

		{#each matches as match, index (index)}
			{#if !isOpen(index)}
				<button
					type="button"
					id="match-{index}"
					class="mfold"
					class:warn={mismatched(match)}
					aria-expanded="false"
					aria-label={t('day.expandMatch', { n: index + 1 })}
					onclick={() => toggleMatch(index)}
				>
					<span class="mnum">{index + 1}</span>
					<span class="fteam home">
						<span class="fname">{teamLabel(match.home)}</span>
						<TeamCrest name={teamLabel(match.home)} color={teams[match.home]?.color} />
					</span>
					<span class="fscore">{match.homeScore} x {match.awayScore}</span>
					<span class="fteam away">
						<TeamCrest name={teamLabel(match.away)} color={teams[match.away]?.color} />
						<span class="fname">{teamLabel(match.away)}</span>
					</span>
					<span class="fend">
						{#if match.lineupChanges.some((c) => c.kind !== GOALKEEPER)}
							<span class="fchanges" title={t('day.lineupChanged')}>
								<Icon name="players" class="size-4" />
							</span>
						{/if}
						{#if mismatched(match)}
							<Icon name="warning" class="size-4 text-[var(--ink-warning)]" />
						{/if}
						<Icon name="chevron" class="size-3" />
					</span>
				</button>
			{:else}
				<div class="match" class:warn={mismatched(match)} id="match-{index}">
					<div class="mtop">
						<span class="mlabel">{t('day.matchNumber', { n: index + 1 })}</span>
						<span class="flex items-center gap-1">
							<button
								type="button"
								class="btn btn-ghost btn-sm hit-44"
								aria-expanded="true"
								onclick={() => toggleMatch(index)}
							>
								{t('day.collapseMatch')}
							</button>
							{#if match.home !== match.away}
								<span class="mmenu">
									<Dropdown
										bind:this={matchMenus[index]}
										class="mmenu-trigger hit-44"
										aria-label={t('day.matchMenu', { n: index + 1 })}
										panelClass="menu w-60 rounded-box border border-base-content/10 bg-base-100 p-2 shadow-lg"
									>
										<Icon name="more" class="size-4" />
										{#snippet content()}
											<li>
												<button type="button" onclick={() => openLineup(index)}>
													<Icon name="players" class="size-4" />
													{t('day.lineupMenuItem')}
												</button>
											</li>
										{/snippet}
									</Dropdown>
								</span>
							{/if}
							<button
								type="button"
								class="mx hit-44"
								aria-label={t('day.removeMatch')}
								onclick={() => removeMatch(index)}
							>
								<Icon name="close" class="size-4" />
							</button>
						</span>
					</div>
					<div class="mrow">
						<select
							class="select select-sm tsel home-team"
							bind:value={() => match.home, (team) => setMatchTeam(index, 'home', team)}
						>
							{#each teams as _team, i (i)}
								<option value={i}>{teamLabel(i)}</option>
							{/each}
						</select>

						{@render scoreStepper(index, match, 'home')}

						<span class="xsep">x</span>

						{@render scoreStepper(index, match, 'away')}

						<select
							class="select select-sm tsel away-team"
							bind:value={() => match.away, (team) => setMatchTeam(index, 'away', team)}
						>
							{#each teams as _team, i (i)}
								<option value={i}>{teamLabel(i)}</option>
							{/each}
						</select>
					</div>

					{#if keeperRow(match, index)}
						<div class="gkrow">
							{@render keeperPick(index, match, match.home)}
							{@render keeperPick(index, match, match.away)}
						</div>
					{/if}
					{#snippet changeChip(/** @type {LineupChangeDraft} */ change)}
						{@const valid = lineupChangeValid(match, change)}
						<button
							type="button"
							class="lchip"
							class:out={change.kind === 'out'}
							class:keeper={change.kind === GOALKEEPER}
							class:stale={!valid}
							title={valid ? lineupChangeTitle(change) : staleLabel(change)}
							onclick={() => openLineup(index)}
						>
							{#if !valid}
								<Icon name="warning" class="size-3" />
							{:else if change.kind === GOALKEEPER}
								<Icon name="glove" class="size-3" />
							{/if}
							{lineupChangeLabel(change)}
						</button>
					{/snippet}
					{#if chipChanges(match, index).length}
						<div class="lchips">
							{#each [match.home, match.away] as team, sideIndex (sideIndex)}
								<div class="lchipcol" class:away={sideIndex === 1}>
									{#each chipChanges(match, index).filter((c) => c.team === team) as change (`${change.kind}:${change.playerId}`)}
										{@render changeChip(change)}
									{/each}
								</div>
							{/each}
							{#if chipChanges(match, index).some((c) => c.team !== match.home && c.team !== match.away)}
								<div class="lchipcol wide">
									{#each chipChanges(match, index).filter((c) => c.team !== match.home && c.team !== match.away) as change (`${change.kind}:${change.playerId}`)}
										{@render changeChip(change)}
									{/each}
								</div>
							{/if}
						</div>
					{/if}

					{#if editingLineup === index && match.home !== match.away}
						<div class="goaledit">
							<div class="ge-head">
								<span class="ge-title">{t('day.lineupTitle', { n: index + 1 })}</span>
								<button
									type="button"
									class="btn btn-ghost btn-sm hit-44"
									onclick={() => (editingLineup = null)}
								>
									{t('common.close')}
								</button>
							</div>

							{#each [match.home, match.away] as team, sideIndex (sideIndex)}
								{@const side = sideIndex === 0 ? 'home' : 'away'}
								{@const completers = match.lineupChanges.filter(
									(c) => c.kind === 'in' && c.team === team && lineupChangeValid(match, c)
								)}
								<div class="lside">
									<span class="sidehead">
										<TeamCrest name={teamLabel(team)} color={teams[team]?.color} />
										{teamLabel(team)}
									</span>

									{#if showsKeepers(match)}
										<span class="blabel">{t('day.goalkeeper')}</span>
										{@render keeperPick(index, match, team)}
									{/if}

									{#if teamPlayers(team).length}
										<span class="blabel">{t('day.leftOut')}</span>
										<div class="scorers">
											{#each teamPlayers(team) as player (player.id)}
												{@const out = leftOut(match, player.id)}
												<button
													type="button"
													class="gchip"
													class:satout={out}
													aria-pressed={out}
													onclick={() => toggleLeftOut(index, team, player.id)}
												>
													{player.name}
												</button>
											{/each}
										</div>
									{/if}

									<span class="blabel" id="completer-{index}-{side}">{t('day.completers')}</span>
									{#if completers.length}
										<div class="scorers">
											{#each completers as change (`${change.kind}:${change.playerId}`)}
												<span class="lchip">
													{lineupChangeLabel(change)}
													<button
														type="button"
														class="lchip-x hit-44"
														aria-label={t('day.removeLineupChange', {
															name: nameById.get(change.playerId) ?? '?'
														})}
														onclick={() => removeLineupChange(index, change.playerId)}
													>
														<Icon name="close" class="size-3" />
													</button>
												</span>
											{/each}
										</div>
									{/if}
									<div class="ladd">
										<Combobox
											options={completerOptions(match)}
											bind:value={
												() => completerPick[side], (value) => (completerPick[side] = value ?? null)
											}
											placeholder={t('day.completerSearch')}
											emptyLabel={t('day.completerNoMatch')}
											clearable={completerPick[side] !== null}
											clearLabel={t('common.remove')}
											aria-labelledby="completer-{index}-{side}"
											class="min-w-0 flex-[2_1_12rem]"
										/>
										{#if completerPick[side] !== null && replacedOptions(match, team).length}
											<Select
												options={replacedOptions(match, team)}
												bind:value={
													() => replacedPick[side], (value) => (replacedPick[side] = value ?? null)
												}
												placeholder={t('day.replacing')}
												clearable={replacedPick[side] !== null}
												clearLabel={t('common.remove')}
												aria-label={t('day.replacingLabel')}
												class="min-w-0 flex-[1_1_9rem]"
											/>
										{/if}
										<button
											type="button"
											class="btn btn-sm btn-soft btn-primary"
											disabled={completerPick[side] === null}
											onclick={() => addCompleter(index, side)}
										>
											{t('common.add')}
										</button>
									</div>
								</div>
							{/each}


							{#each match.lineupChanges.filter((c) => !lineupChangeValid(match, c)) as change (`${change.kind}:${change.playerId}`)}
								<p class="flex w-full items-start gap-2 text-xs text-[var(--ink-warning)]">
									<Icon name="warning" class="size-4 shrink-0" />
									<span>
										{staleLabel(change)}
										<button
											type="button"
											class="btn btn-soft btn-error btn-xs hit-44 ml-1"
											onclick={() => removeLineupChange(index, change.playerId)}
										>
											{t('common.remove')}
										</button>
									</span>
								</p>
							{/each}
						</div>
					{/if}

					{#if match.home === match.away}
						<p class="mwarn">{t('day.sameTeamTwice')}</p>
					{:else if trackScorers}
						{#snippet goalTag(/** @type {GoalDraft} */ goal, /** @type {number} */ goalIndex)}
							{@const open = editingGoal?.match === index && editingGoal?.goal === goalIndex}
							<button
								type="button"
								class="goaltag"
								class:own={goal.ownGoal}
								class:open
								aria-expanded={open}
								onclick={() => openGoal(index, goalIndex)}
								title={t('day.editGoal', { name: nameById.get(goal.playerId) ?? '?' })}
							>
								<GoalMark
									player={nameById.get(goal.playerId) ?? '?'}
									assist={goal.assistId ? (nameById.get(goal.assistId) ?? '?') : null}
									ownGoal={goal.ownGoal}
									showAssist={trackAssists}
								/>
								<Icon name="chevron" class="size-3" />
							</button>
						{/snippet}
						{#if sidePlayers(match, match.home).length || sidePlayers(match, match.away).length}
							<div class="sides">
								{#each [match.home, match.away] as team, sideIndex (team)}
									{@const side = sideIndex === 0 ? 'home' : 'away'}
									<div class="sidecol">
										<span class="sidehead">
											<TeamCrest name={teamLabel(team)} color={teams[team]?.color} />
											{teamLabel(team)}
										</span>
										<div class="scorers">
											{#each sidePlayers(match, team) as player (player.id)}
												{@const count = goalsBy(match, player.id)}
												<button
													type="button"
													class="gchip"
													class:has={count > 0}
													onclick={() => addGoal(index, player.id)}
												>
													{player.name}
													{#if count > 0}<span class="gcount">{count}</span>{/if}
												</button>
											{/each}
										</div>
										{#if match.goals.some((goal) => creditedSide(match, goal, teamOf) === side)}
											<div class="sidegoals">
												{#each match.goals as goal, goalIndex (goalIndex)}
													{#if creditedSide(match, goal, teamOf) === side}
														{@render goalTag(goal, goalIndex)}
													{/if}
												{/each}
											</div>
										{/if}
									</div>
								{/each}
							</div>
						{/if}
						{#if editingGoal?.match === index && match.goals[editingGoal.goal]}
							{@const goalIndex = editingGoal.goal}
							{@const goal = match.goals[goalIndex]}
							<div class="goaledit">
								<div class="ge-head">
									<span class="ge-title">
										{t('day.goalOf', { name: nameById.get(goal.playerId) ?? '?' })}
									</span>
									<button
										type="button"
										class="btn btn-ghost btn-sm hit-44"
										onclick={() => (editingGoal = null)}
									>
										{t('common.close')}
									</button>
								</div>

								<label class="check">
									<input
										type="checkbox"
										class="checkbox checkbox-sm"
										checked={goal.ownGoal}
										onchange={() => toggleOwnGoal(index, goalIndex)}
									/>
									<span>{t('day.markOwnGoal')}</span>
								</label>

								{#if trackAssists && !goal.ownGoal}
									<div class="block">
										<span class="blabel">{t('day.assist')}</span>
										<div class="scorers">
											<button
												type="button"
												class="gchip"
												class:has={goal.assistId === null}
												onclick={() => setAssist(index, goalIndex, null)}
											>
												{t('day.noAssist')}
											</button>
											{#each assistOptions(match, goal) as option (option.id)}
												<button
													type="button"
													class="gchip"
													class:has={goal.assistId === option.id}
													onclick={() => setAssist(index, goalIndex, option.id)}
												>
													{option.name}
												</button>
											{/each}
										</div>
									</div>
								{/if}

								<button
									type="button"
									class="btn btn-soft btn-error btn-sm self-start"
									onclick={() => removeGoal(index, goalIndex)}
								>
									{t('day.removeGoal')}
								</button>
							</div>
						{/if}
					{/if}
					{#if match.home !== match.away}
						{#if match.goals.some((goal) => creditedSide(match, goal, teamOf) === null)}
							<div class="goallist">
								{#each match.goals as goal, goalIndex (goalIndex)}
									{#if creditedSide(match, goal, teamOf) === null}
										<p class="flex w-full items-start gap-2 text-xs text-[var(--ink-warning)]">
											<Icon name="warning" class="size-4 shrink-0" />
											<span>
												{t(leftOut(match, goal.playerId) ? 'day.goalLeftOut' : 'day.goalOffMatch', {
													name: nameById.get(goal.playerId) ?? '?'
												})}
												<button
													type="button"
													class="btn btn-soft btn-error btn-xs hit-44 ml-1"
													onclick={() => removeGoal(index, goalIndex)}
												>
													{t('day.removeGoal')}
												</button>
											</span>
										</p>
									{/if}
								{/each}
							</div>
						{/if}
						{#if match.goals.some((goal) => fixableAssist(match, goal))}
							<div class="goallist">
								{#each match.goals as goal, goalIndex (goalIndex)}
									{#if fixableAssist(match, goal)}
										<p class="flex w-full items-start gap-2 text-xs text-[var(--ink-warning)]">
											<Icon name="warning" class="size-4 shrink-0" />
											<span>
												{t('day.assistOffSide', { name: nameById.get(goal.assistId ?? 0) ?? '?' })}
												<button
													type="button"
													class="btn btn-soft btn-error btn-xs hit-44 ml-1"
													onclick={() => setAssist(index, goalIndex, null)}
												>
													{t('day.removeAssist')}
												</button>
											</span>
										</p>
									{/if}
								{/each}
							</div>
						{/if}
					{/if}
				</div>
			{/if}
		{/each}

		{#snippet pairLabel(/** @type {number} */ home, /** @type {number} */ away)}
			<span class="nextpair">
				<TeamCrest name={teamLabel(home)} color={teams[home]?.color} />
				{teamLabel(home)}
				<span class="xsep">x</span>
				{teamLabel(away)}
				<TeamCrest name={teamLabel(away)} color={teams[away]?.color} />
			</span>
		{/snippet}

		{#if upcomingPairs.length}
			<div class="nextmatch">
				{#if upcomingPairs.length > 1}
					<p class="nextq">{t('day.nextMatchChoice')}</p>
					<div class="nextchoices">
						{#each upcomingPairs as pair (`${pair.home}-${pair.away}`)}
							<button
								type="button"
								class="btn btn-soft btn-primary"
								onclick={() => addMatch(pair.home, pair.away)}
							>
								{@render pairLabel(pair.home, pair.away)}
							</button>
						{/each}
					</div>
				{:else}
					{@const pair = upcomingPairs[0]}
					<button
						type="button"
						class="btn btn-soft btn-primary nextbtn"
						onclick={() => addMatch(pair.home, pair.away)}
					>
						<Icon name="plus" class="size-4" />
						<span>{matches.length ? t('day.nextMatch') : t('day.firstMatch')}</span>
						{@render pairLabel(pair.home, pair.away)}
					</button>
				{/if}
			</div>
		{/if}
	</section>

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="block">
			<span class="blabel" id="mvp-label">{t('day.mvp')}</span>
			<Combobox
				options={mvpOptions}
				bind:value={() => (mvpPlaying ? mvpId : null), (value) => (mvpId = value ?? '')}
				placeholder={t('day.mvpSearch')}
				emptyLabel={t('day.mvpNoMatch')}
				clearable={mvpPlaying}
				clearLabel={t('common.remove')}
				aria-labelledby="mvp-label"
				class="w-full"
			/>
		</div>

		<div class="block">
			<label class="blabel" for="notes">{t('day.notes')}</label>
			<textarea
				id="notes"
				class="textarea w-full"
				rows="2"
				maxlength={MAX_NOTES_LENGTH}
				bind:value={notes}
			></textarea>
		</div>
	</section>

	<SaveBar>
		{#snippet status()}
			{#if problems.length}
				<span class="text-error">{problems[0]}</span>
			{:else if !matches.length}
				<span class="text-base-content/65">{t('day.needMatch')}</span>
			{:else if mismatchCount > 0}
				<span class="text-[var(--ink-warning)]">{t('day.goalMismatch')}</span>
			{:else}
				<span class="text-base-content/65">
					{t('day.matchCount', { count: matches.length })}
				</span>
			{/if}
		{/snippet}
		<button type="button" class="btn" onclick={oncancel}>{t('common.cancel')}</button>
		<button
			type="button"
			class="btn btn-primary"
			disabled={saving || submitting || !canSave}
			onclick={save}
		>
			{saving || submitting ? t('day.saving') : t('day.save')}
		</button>
	</SaveBar>

	{#if formError}
		<div class="alert alert-soft alert-error">{formError}</div>
	{/if}
</form>

<style>
	.sheet {
		display: flex;
		flex-direction: column;
		gap: 16px;
		padding-bottom: 96px;
	}
	.draft {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.sec-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.stitle {
		font-size: 0.78rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.when-where {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
		gap: 16px;
	}
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.venue-row {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.teamtabs {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	.teamtab {
		display: inline-flex;
		align-items: stretch;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
		background: var(--color-base-100);
	}
	.teamtab.sel {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 12%, transparent);
	}
	.teamtab:global([data-sortable-dragging]) {
		border-color: var(--color-primary);
		box-shadow: 0 6px 16px color-mix(in oklch, var(--color-base-content) 22%, transparent);
		transform: scale(1.04);
	}
	.teamtab-pick.after-grip {
		padding-left: 2px;
	}
	.teamtab-pick {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		min-height: 44px;
		padding: 0 10px;
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		font-size: 0.84rem;
		cursor: pointer;
	}
	.teamtab.sel .tname {
		font-weight: 700;
		color: var(--ink-primary);
	}
	.teamtab-x {
		display: grid;
		place-items: center;
		width: 28px;
		background: none;
		border: 0;
		border-left: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.teamtab-x:hover {
		color: var(--color-error);
	}
	.teamname {
		text-transform: lowercase;
	}
	.match {
		display: flex;
		flex-direction: column;
		gap: 10px;
		padding: 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-field);
	}
	.match.warn,
	.mfold.warn {
		border-color: color-mix(in oklch, var(--color-warning) 55%, transparent);
	}
	.mtop {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		margin: -4px -4px -4px 0;
	}
	.mlabel {
		font-size: 0.72rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.mfold {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto minmax(0, 1fr) auto;
		align-items: center;
		gap: 8px;
		width: 100%;
		min-height: 44px;
		padding: 6px 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-base-content) 3%, transparent);
		color: var(--color-base-content);
		font: inherit;
		font-size: 0.84rem;
		text-align: left;
		cursor: pointer;
	}
	.mfold:hover {
		border-color: var(--color-primary);
	}
	.mnum {
		min-width: 1.6em;
		color: var(--ink-muted);
		font-size: 0.72rem;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}
	.fteam {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
	}
	.fteam.home {
		justify-content: flex-end;
	}
	.fname {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.fscore {
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.fend {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		color: var(--ink-muted);
	}
	.sides {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px;
	}
	.sidecol {
		display: flex;
		flex-direction: column;
		gap: 6px;
		min-width: 0;
	}
	.sidecol + .sidecol {
		padding-left: 12px;
		border-left: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.sidehead {
		display: flex;
		align-items: center;
		gap: 6px;
		font-size: 0.72rem;
		font-weight: 700;
		color: var(--ink-muted);
	}
	.nextmatch {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.nextbtn {
		justify-content: flex-start;
		flex-wrap: wrap;
		height: auto;
		min-height: 48px;
		padding-block: 8px;
		gap: 8px;
	}
	.nextpair {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-weight: 700;
	}
	.nextq {
		font-size: 0.86rem;
		font-weight: 600;
	}
	.nextchoices {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	.nextchoices :global(.btn) {
		flex: 1 1 140px;
	}
	.mrow {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
		grid-template-areas:
			'home-team . away-team'
			'home-score sep away-score';
		align-items: center;
		gap: 8px 6px;
	}
	.home-team {
		grid-area: home-team;
	}
	.away-team {
		grid-area: away-team;
	}
	.home-score {
		grid-area: home-score;
		justify-self: center;
	}
	.away-score {
		grid-area: away-score;
		justify-self: center;
	}
	.mrow .xsep {
		grid-area: sep;
	}
	.tsel {
		width: 100%;
		min-width: 0;
	}
	@media (min-width: 640px) {
		.mrow {
			grid-template-columns: minmax(0, 1fr) auto auto auto minmax(0, 1fr);
			grid-template-areas: 'home-team home-score sep away-score away-team';
		}
	}
	.stepper {
		display: inline-flex;
		align-items: center;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
	}
	.stepbtn {
		width: 32px;
		min-height: 36px;
		background: color-mix(in oklch, var(--color-base-content) 5%, transparent);
		border: 0;
		color: var(--color-base-content);
		font-size: 1rem;
		line-height: 1;
		cursor: pointer;
	}
	.stepbtn:hover {
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
	}
	.scoreinput {
		width: 42px;
		min-height: 36px;
		border: 0;
		background: transparent;
		color: inherit;
		font: inherit;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		text-align: center;
		-moz-appearance: textfield;
		appearance: textfield;
	}
	.scoreinput::-webkit-outer-spin-button,
	.scoreinput::-webkit-inner-spin-button {
		-webkit-appearance: none;
		margin: 0;
	}
	.xsep {
		color: var(--ink-muted);
		font-size: 0.8rem;
	}
	.mx {
		display: grid;
		place-items: center;
		width: 32px;
		min-height: 36px;
		margin-left: auto;
		background: none;
		border: 0;
		border-radius: var(--radius-field);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.mx:hover {
		color: var(--color-error);
	}
	.mmenu {
		display: contents;
	}
	.mmenu :global(.mmenu-trigger) {
		display: grid;
		place-items: center;
		width: 32px;
		min-height: 36px;
		background: none;
		border: 0;
		border-radius: var(--radius-field);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.mmenu :global(.mmenu-trigger:hover),
	.mmenu :global(.mmenu-trigger[aria-expanded='true']) {
		color: var(--color-base-content);
	}
	.scorers {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
	}
	.gchip {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		min-height: 32px;
		padding: 4px 10px;
		border: 1px dashed color-mix(in oklch, var(--color-base-content) 22%, transparent);
		border-radius: var(--radius-field);
		background: none;
		color: var(--ink-muted);
		font-size: 0.78rem;
		cursor: pointer;
	}
	.gchip:hover {
		color: var(--color-base-content);
		border-color: var(--color-primary);
	}
	.gchip.has {
		border-style: solid;
		color: var(--color-base-content);
	}
	.gcount {
		display: inline-grid;
		place-items: center;
		min-width: 1.35em;
		height: 1.35em;
		border-radius: 999px;
		background: var(--color-primary);
		color: var(--color-primary-content);
		font-size: 0.66rem;
		font-weight: 700;
	}
	.goallist {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		padding-top: 8px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.sidegoals {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		padding-top: 8px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.goaltag {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		min-height: 36px;
		padding: 3px 11px;
		border: 0;
		border-radius: 999px;
		background: color-mix(in oklch, var(--color-primary) 14%, transparent);
		color: var(--ink-primary);
		font-size: 0.74rem;
		font-weight: 600;
		cursor: pointer;
	}
	.goaltag.own {
		background: color-mix(in oklch, var(--color-warning) 18%, transparent);
		color: var(--ink-warning);
	}
	.goaltag.open {
		outline: 2px solid var(--color-primary);
		outline-offset: 1px;
	}
	.goaledit {
		display: flex;
		flex-direction: column;
		gap: 10px;
		margin-top: 4px;
		padding: 12px;
		border: 1px solid color-mix(in oklch, var(--color-primary) 40%, transparent);
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-primary) 6%, transparent);
	}
	.ge-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
	}
	.ge-title {
		font-weight: 700;
		font-size: 0.86rem;
	}
	.check {
		display: flex;
		align-items: center;
		gap: 10px;
		min-height: 44px;
		font-size: 0.84rem;
		cursor: pointer;
	}
	.mwarn {
		font-size: 0.76rem;
		color: var(--color-error);
	}
	.fchanges {
		display: inline-flex;
	}
	.lchips {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 5px 12px;
	}
	.lchipcol {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		min-width: 0;
	}
	.lchipcol.away {
		justify-content: flex-end;
	}
	.lchipcol.wide {
		grid-column: 1 / -1;
	}
	.lchip {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		min-height: 28px;
		padding: 2px 9px;
		border: 0;
		border-radius: 999px;
		background: color-mix(in oklch, var(--color-base-content) 8%, transparent);
		color: var(--color-base-content);
		font: inherit;
		font-size: 0.74rem;
		font-weight: 600;
		cursor: pointer;
	}
	span.lchip {
		cursor: default;
		padding-right: 2px;
	}
	.lchip.out {
		color: var(--ink-muted);
	}
	.lchip.stale {
		background: color-mix(in oklch, var(--color-warning) 18%, transparent);
		color: var(--ink-warning);
	}
	.lchip-x {
		display: grid;
		place-items: center;
		width: 22px;
		height: 22px;
		border: 0;
		border-radius: 999px;
		background: none;
		color: var(--ink-muted);
		cursor: pointer;
	}
	.lchip-x:hover {
		color: var(--color-error);
	}
	.lside {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.lside + .lside {
		padding-top: 10px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.ladd {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px;
	}
	.lchip.keeper {
		color: var(--ink-muted);
	}
	.gkrow {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 6px 12px;
	}
	.gkpick {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
	}
	.gkfixed {
		font-size: 0.78rem;
		color: var(--ink-muted);
	}
	.gkmark {
		display: inline-grid;
		place-items: center;
		min-width: 34px;
		min-height: 36px;
		border: 1px solid var(--color-primary);
		border-left: 0;
		border-radius: 0 var(--radius-field) var(--radius-field) 0;
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
		color: var(--ink-primary);
	}
	.keepers {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.keeper {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 8px;
	}
	.kname {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		min-width: 6rem;
		font-size: 0.86rem;
		font-weight: 600;
	}
	.kx {
		display: grid;
		place-items: center;
		width: 32px;
		min-height: 36px;
		background: none;
		border: 0;
		border-radius: var(--radius-field);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.kx:hover {
		color: var(--color-error);
	}
	.gchip.satout {
		border-style: solid;
		border-color: color-mix(in oklch, var(--color-warning) 55%, transparent);
		color: var(--ink-warning);
		text-decoration: line-through;
	}
	.sheet > :global(.savebar) {
		margin-bottom: -96px;
	}
</style>
