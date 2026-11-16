<script module>
	/**
	 * @typedef {{
	 *   step: 'setup'|'pick',
	 *   mode: 'free'|'snake',
	 *   presentIds: number[],
	 *   captainIds: number[],
	 *   order: number[],
	 *   picks: number[],
	 *   freeTeams: number[][]
	 * }} PickerState
	 */

	/** @param {number[][]} teams @param {number} count */
	function fit(teams, count) {
		return Array.from({ length: count }, (_, index) => [...(teams[index] ?? [])]);
	}

	/** @param {unknown} value @returns {number[]} */
	function ids(value) {
		return Array.isArray(value) ? value.filter(Number.isInteger) : [];
	}

	/** @param {number[][]} teams @returns {PickerState} */
	export function newPicker(teams) {
		return {
			step: 'setup',
			mode: 'free',
			presentIds: teams.flat(),
			captainIds: [],
			order: [],
			picks: [],
			freeTeams: teams.map((ids) => [...ids])
		};
	}

	/**
	 * @param {any} raw @param {Set<number>} knownIds @param {number} teamCount
	 * @returns {PickerState|null}
	 */
	export function restorePicker(raw, knownIds, teamCount) {
		if (!raw || typeof raw !== 'object') return null;
		const presentIds = [...new Set(ids(raw.presentIds))].filter((id) => knownIds.has(id));
		const present = new Set(presentIds);
		const captainIds = [...new Set(ids(raw.captainIds))]
			.filter((id) => present.has(id))
			.slice(0, teamCount);
		const order = ids(raw.order);
		const drawn =
			captainIds.length === teamCount &&
			order.length === teamCount &&
			captainIds.every((_, index) => order.includes(index));
		const placed = new Set(captainIds);
		const picks = drawn
			? ids(raw.picks).filter((id) => present.has(id) && !placed.has(id) && placed.add(id))
			: [];
		const assigned = new Set();
		const rawTeams = Array.isArray(raw.freeTeams) ? raw.freeTeams : [];
		const freeTeams = rawTeams.map((/** @type {unknown} */ team) =>
			ids(team).filter((id) => present.has(id) && !assigned.has(id) && assigned.add(id))
		);
		const mode = raw.mode === 'snake' ? 'snake' : 'free';
		return {
			step: raw.step === 'pick' && (mode === 'free' || drawn) ? 'pick' : 'setup',
			mode,
			presentIds,
			captainIds,
			order: drawn ? order : [],
			picks,
			freeTeams: fit(freeTeams, teamCount)
		};
	}

	/** @param {number} index @param {number[]} order */
	function snakeTeam(index, order) {
		const size = order.length;
		const slot = index % size;
		return order[Math.floor(index / size) % 2 === 0 ? slot : size - 1 - slot];
	}

	/** @param {PickerState} picker @returns {number[][]} */
	function pickedTeams(picker) {
		if (picker.mode === 'free') return picker.freeTeams;
		const teams = picker.captainIds.map((id) => [id]);
		if (picker.order.length === teams.length) {
			picker.picks.forEach((id, index) => teams[snakeTeam(index, picker.order)].push(id));
		}
		return teams;
	}
</script>

<script>
	import { onMount, tick } from 'svelte';
	import { Avatar, Modal, SegmentedControl } from '@viniaraujo68/plinth/components';
	import { dayTypeOptions, hasBothDayTypes } from '$lib/dayType.js';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { fold } from '$lib/fold.js';
	import { errorMessage, get } from '$lib/http.js';
	import { formatAverage, formatRate } from '$lib/format.svelte.js';
	import { ownerPhotoUrl } from '$lib/photo.js';
	import FormDots from './FormDots.svelte';
	import Icon from './Icon.svelte';
	import TeamCrest from './TeamCrest.svelte';

	const LINES = ['goalkeeper', 'defense', 'midfield', 'attack'];

	/**
	 * @type {{
	 *   picker: PickerState,
	 *   groupId: number|string,
	 *   players: import('$lib/types.js').Player[],
	 *   teamCount: number,
	 *   trackScorers: boolean,
	 *   trackAssists: boolean,
	 *   teamLook: (index: number) => { name: string, color: string },
	 *   onapply: (teams: number[][]) => unknown,
	 *   oncancel: () => void
	 * }}
	 */
	let {
		picker = $bindable(),
		groupId,
		players,
		teamCount,
		trackScorers,
		trackAssists,
		teamLook,
		onapply,
		oncancel
	} = $props();

	let query = $state('');
	let activeTeam = $state(0);
	let spotlight = $state(/** @type {number|null} */ (null));
	/** @type {HTMLElement|undefined} */
	let root = $state();
	/** @type {ReturnType<typeof setInterval>|undefined} */
	let drawTimer;
	let rows = $state(/** @type {Map<number, import('$lib/types.js').PlayerRow>} */ (new Map()));
	let lineByCode = $state(/** @type {Map<string, string>} */ (new Map()));
	let statsError = $state('');
	let positionsError = $state('');
	let minMatchdays = $state(0);
	let days = $state(/** @type {import('$lib/types.js').Days|null} */ (null));
	let chosenDayType = $state(/** @type {import('$lib/types.js').DayType|null} */ (null));
	const dayType = $derived(chosenDayType ?? (teamCount === 2 ? 'single' : 'rotation'));
	/** @typedef {'rate'|'goals'|'assists'|'conceded'} SortKey */
	let sortBy = $state(/** @type {SortKey} */ ('rate'));
	const sortKeys = $derived(
		/** @type {SortKey[]} */ ([
			'rate',
			...(trackScorers ? ['goals'] : []),
			...(trackScorers && trackAssists ? ['assists'] : []),
			'conceded'
		])
	);
	const shownStat = $derived(sortBy === 'rate' ? (trackScorers ? 'goals' : null) : sortBy);
	let cardId = $state(/** @type {number|null} */ (null));
	let cardModal = $state(/** @type {import('@viniaraujo68/plinth/components').Modal|undefined} */ (undefined));

	$effect(() => () => clearInterval(drawTimer));

	onMount(async () => {
		try {
			const positions = await get(`/groups/${groupId}/positions`);
			lineByCode = new Map(
				positions.map((/** @type {import('$lib/types.js').Position} */ p) => [p.code, p.line])
			);
		} catch (err) {
			positionsError = errorMessage(err);
		}
	});

	$effect(() => {
		const wanted = dayType;
		let stale = false;
		(async () => {
			try {
				let stats = await get(`/groups/${groupId}/stats?day_type=${wanted}`);
				if (!stale && !stats.total_matchdays && wanted !== 'all') {
					stats = await get(`/groups/${groupId}/stats`);
				}
				if (stale) return;
				statsError = '';
				days = stats.days;
				minMatchdays = stats.min_matchdays;
				rows = new Map(
					stats.ranking.map((/** @type {import('$lib/types.js').PlayerRow} */ row) => [
						row.player_id,
						row
					])
				);
			} catch (err) {
				if (!stale) statsError = errorMessage(err);
			}
		})();
		return () => {
			stale = true;
		};
	});

	const nameById = $derived(new Map(players.map((p) => [p.id, p.name])));
	const playerById = $derived(new Map(players.map((p) => [p.id, p])));

	/** @param {number} id */
	function lineOf(id) {
		const code = playerById.get(id)?.positions[0];
		return (code && lineByCode.get(code)) || null;
	}

	/** @param {number} id */
	function statOf(id) {
		const row = rows.get(id);
		return row?.matchdays ? row : null;
	}

	/** @param {number} id */
	function fewDays(id) {
		const row = statOf(id);
		return row !== null && !row.qualified;
	}

	/** @param {number} id */
	function historyTier(id) {
		const row = statOf(id);
		return row === null ? 2 : row.qualified ? 0 : 1;
	}
	const byName = (/** @type {number} */ a, /** @type {number} */ b) =>
		(nameById.get(a) ?? '').localeCompare(nameById.get(b) ?? '', localeTag());

	const present = $derived(new Set(picker.presentIds));
	const presentSorted = $derived([...picker.presentIds].sort(byName));
	const foldedQuery = $derived(fold(query));
	const shownPlayers = $derived(
		foldedQuery ? players.filter((p) => fold(p.name).includes(foldedQuery)) : players
	);
	const searchTarget = $derived(
		foldedQuery
			? (shownPlayers.find((p) => fold(p.name) === foldedQuery) ??
					shownPlayers.find((p) => !present.has(p.id)) ??
					shownPlayers[0] ??
					null)
			: null
	);

	const snake = $derived(picker.mode === 'snake');
	const teams = $derived(pickedTeams(picker));
	const placed = $derived(new Map(teams.flatMap((ids, team) => ids.map((id) => [id, team]))));
	const pool = $derived(presentSorted.filter((id) => !placed.has(id)));
	const drawing = $derived(spotlight !== null);
	const turn = $derived(
		snake && !drawing && pool.length && picker.order.length
			? snakeTeam(picker.picks.length, picker.order)
			: null
	);
	const shownLines = $derived(
		LINES.filter((line) => picker.presentIds.some((id) => lineOf(id) === line))
	);
	const summaries = $derived(
		teams.map((ids) => {
			const rated = ids.flatMap((id) => statOf(id) ?? []);
			return {
				rate: rated.length ? rated.reduce((sum, r) => sum + r.win_rate, 0) / rated.length : null,
				goals: rated.length ? rated.reduce((sum, r) => sum + r.goals_per_match, 0) : null,
				lines: shownLines.map((line) => ({
					line,
					count: ids.filter((id) => lineOf(id) === line).length
				}))
			};
		})
	);
	const focusTeam = $derived(snake ? turn : activeTeam);
	const sortedPool = $derived.by(() => {
		/** @param {number} id */
		const score = (id) => {
			const stat = statOf(id);
			if (!stat) return -Number.MAX_VALUE;
			if (sortBy === 'goals') return stat.goals_per_match;
			if (sortBy === 'assists') return stat.assists_per_match;
			if (sortBy === 'conceded') {
				return stat.matches ? -stat.goals_conceded_per_match : -Number.MAX_VALUE;
			}
			return stat.win_rate;
		};
		return [...pool].sort(
			(a, b) =>
				historyTier(a) - historyTier(b) ||
				score(b) - score(a) ||
				(rows.get(b)?.matchdays ?? 0) - (rows.get(a)?.matchdays ?? 0) ||
				byName(a, b)
		);
	});
	/**
	 * @param {import('$lib/types.js').PlayerRow} stat
	 * @param {SortKey} key
	 */
	function perMatch(stat, key) {
		if (key === 'assists') return stat.assists_per_match;
		if (key === 'conceded') return stat.goals_conceded_per_match;
		return stat.goals_per_match;
	}

	const canChoose = $derived(!drawing && !(snake && turn === null));
	const cardPlayer = $derived(cardId === null ? null : (playerById.get(cardId) ?? null));
	const cardRow = $derived(cardId === null ? null : (rows.get(cardId) ?? null));
	const cardStat = $derived(cardId === null ? null : statOf(cardId));
	const captainsFull = $derived(picker.captainIds.length >= teamCount);
	const canStart = $derived(
		snake ? picker.captainIds.length === teamCount : picker.presentIds.length > 0
	);
	const canApply = $derived(!drawing && teams.filter((ids) => ids.length).length >= 2);

	/** @param {number} team */
	function label(team) {
		return teamLook(team).name;
	}

	/** @param {'free'|'snake'} mode */
	function setMode(mode) {
		picker.mode = mode;
	}

	/** @param {number} id */
	function dropPlayer(id) {
		picker.presentIds = picker.presentIds.filter((other) => other !== id);
		picker.freeTeams = picker.freeTeams.map((ids) => ids.filter((other) => other !== id));
		if (picker.captainIds.includes(id)) {
			picker.captainIds = picker.captainIds.filter((other) => other !== id);
			picker.order = [];
			picker.picks = [];
		}
		const pickIndex = picker.picks.indexOf(id);
		if (pickIndex !== -1) picker.picks = picker.picks.slice(0, pickIndex);
	}

	/** @param {KeyboardEvent} ev */
	function onSearchKeydown(ev) {
		if (ev.key === 'Escape' && query) {
			ev.preventDefault();
			query = '';
			return;
		}
		if (ev.key !== 'Enter' || !searchTarget) return;
		ev.preventDefault();
		togglePresent(searchTarget.id);
		query = '';
	}

	/** @param {number} id */
	async function togglePresent(id) {
		if (!present.has(id)) {
			picker.presentIds = [...picker.presentIds, id];
			return;
		}
		if (snake && picker.captainIds.includes(id) && picker.picks.length && !(await confirmRestart()))
			return;
		const pickIndex = picker.picks.indexOf(id);
		if (
			pickIndex !== -1 &&
			pickIndex < picker.picks.length - 1 &&
			!(await confirm({
				title: t('picker.unpickTitle'),
				description: t('picker.unpickBody', { name: nameById.get(id) ?? '?' }),
				confirmLabel: t('picker.restartAction'),
				danger: true
			}))
		)
			return;
		dropPlayer(id);
	}

	function confirmRestart() {
		return confirm({
			title: t('picker.restartTitle'),
			description: t('picker.restartBody'),
			confirmLabel: t('picker.restartAction'),
			danger: true
		});
	}

	/** @param {number} id */
	async function toggleCaptain(id) {
		if (picker.picks.length && !(await confirmRestart())) return;
		picker.captainIds = picker.captainIds.includes(id)
			? picker.captainIds.filter((other) => other !== id)
			: [...picker.captainIds, id];
		picker.order = [];
		picker.picks = [];
	}

	async function start() {
		if (snake && picker.order.length !== teamCount) draw();
		picker.step = 'pick';
		await tick();
		root?.scrollIntoView({ block: 'start' });
	}

	function draw() {
		const order = picker.captainIds.map((_, index) => index);
		for (let i = order.length - 1; i > 0; i--) {
			const j = Math.floor(Math.random() * (i + 1));
			[order[i], order[j]] = [order[j], order[i]];
		}
		picker.order = order;
		picker.picks = [];
		if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		let ticks = 0;
		spotlight = 0;
		clearInterval(drawTimer);
		drawTimer = setInterval(() => {
			ticks += 1;
			if (ticks >= 14 && spotlight === order[0]) {
				clearInterval(drawTimer);
				spotlight = null;
				return;
			}
			spotlight = ((spotlight ?? 0) + 1) % order.length;
		}, 110);
	}

	/** @param {number} id */
	function choose(id) {
		if (snake) {
			if (turn !== null) picker.picks = [...picker.picks, id];
			return;
		}
		picker.freeTeams = picker.freeTeams.map((ids, team) =>
			team === activeTeam ? [...ids, id] : ids
		);
	}

	/** @param {number} id */
	function release(id) {
		if (snake) return;
		picker.freeTeams = picker.freeTeams.map((ids) => ids.filter((other) => other !== id));
	}

	function undo() {
		picker.picks = picker.picks.slice(0, -1);
	}

	/** @param {number} id */
	function openCard(id) {
		cardId = id;
		cardModal?.show();
	}

	function chooseFromCard() {
		if (cardId !== null) choose(cardId);
		cardModal?.close();
	}
</script>

<div class="picker" bind:this={root}>
	{#if picker.step === 'setup'}
		<div class="modes" role="group" aria-label={t('picker.open')}>
			<button
				type="button"
				class="btn btn-sm tap"
				class:btn-soft={!snake}
				class:btn-primary={!snake}
				aria-pressed={!snake}
				onclick={() => setMode('free')}
			>
				{t('picker.free')}
			</button>
			<button
				type="button"
				class="btn btn-sm tap"
				class:btn-soft={snake}
				class:btn-primary={snake}
				aria-pressed={snake}
				onclick={() => setMode('snake')}
			>
				{t('picker.snake')}
			</button>
		</div>

		<div class="block">
			<div class="blabels">
				<label class="blabel" for="picker-search">
					{t('picker.present')} <span class="tcount">{picker.presentIds.length}</span>
				</label>
				{#if snake}
					<span class="blabel">
						{t('picker.captains')}
						<span class="tcount">{picker.captainIds.length}/{teamCount}</span>
					</span>
				{/if}
			</div>
			<label class="input w-full">
				<Icon name="search" class="size-4 opacity-60" />
				<input
					id="picker-search"
					type="search"
					class="grow"
					placeholder={t('picker.search')}
					bind:value={query}
					onkeydown={onSearchKeydown}
					autocapitalize="none"
					autocomplete="off"
					enterkeyhint="done"
				/>
			</label>
			{#if searchTarget}
				<p class="tiphint">
					{t(present.has(searchTarget.id) ? 'picker.enterUnmarks' : 'picker.enterMarks', {
						name: searchTarget.name
					})}
				</p>
			{/if}
			<div class="roster">
				{#each shownPlayers as player (player.id)}
					{@const isCaptain = picker.captainIds.includes(player.id)}
					<span class="pchip-wrap">
						<button
							type="button"
							class="pchip"
							class:on={present.has(player.id)}
							class:target={searchTarget?.id === player.id}
							aria-pressed={present.has(player.id)}
							onclick={() => togglePresent(player.id)}
						>
							{player.name}
						</button>
						{#if snake && present.has(player.id)}
							<button
								type="button"
								class="capbtn"
								class:on={isCaptain}
								aria-pressed={isCaptain}
								aria-label={t('picker.captainLabel', { name: player.name })}
								disabled={captainsFull && !isCaptain}
								onclick={() => toggleCaptain(player.id)}
							>
								C
							</button>
						{/if}
					</span>
				{/each}
			</div>
		</div>

		<div class="actions">
			<button type="button" class="btn btn-sm" onclick={oncancel}>{t('common.cancel')}</button>
			<button type="button" class="btn btn-sm btn-primary" disabled={!canStart} onclick={start}>
				{snake && picker.order.length !== teamCount
					? t('picker.draw')
					: t('picker.next')}
			</button>
		</div>
	{:else}
		{#if drawing}
			<p class="turn" aria-live="polite">{t('picker.drawing')}</p>
		{:else if turn !== null}
			<p class="turn" aria-live="polite">
				<TeamCrest name={label(turn)} color={teamLook(turn).color} class="size-6" />
				{t('picker.turn', { name: nameById.get(picker.captainIds[turn]) ?? '?' })}
			</p>
		{/if}

		<div class="board" class:solo={!pool.length}>
			<div class="teams">
				{#each teams as ids, team (team)}
					{@const look = teamLook(team)}
					{@const sum = summaries[team]}
					<div
						class="team"
						class:sel={!snake && activeTeam === team}
						class:now={turn === team || spotlight === team}
					>
						{#if snake}
							{#if !drawing && picker.order.length}
								<span class="seat">{picker.order.indexOf(team) + 1}º</span>
							{/if}
							<div class="thead">
								<TeamCrest name={look.name} color={look.color} />
								<span class="tname">{look.name}</span>
							</div>
						{:else}
							<button
								type="button"
								class="thead"
								aria-pressed={activeTeam === team}
								onclick={() => (activeTeam = team)}
							>
								<TeamCrest name={look.name} color={look.color} />
								<span class="tname">{look.name}</span>
							</button>
						{/if}
						<div class="tsum">
							<span title={t('metric.win_rate')}>{formatRate(sum.rate)}</span>
							{#if trackScorers}
								<span title={t('picker.goalsPerMatchLabel')}>
									{sum.goals === null ? '—' : t('picker.goalsPerMatch', { n: formatAverage(sum.goals) })}
								</span>
							{/if}
						</div>
						{#if sum.lines.length}
							<div class="tlines">
								{#each sum.lines as l (l.line)}
									<span class="tline" class:zero={!l.count}>{l.count} {t(`line.short.${l.line}`)}</span>
								{/each}
							</div>
						{/if}
						<ul class="members">
							{#each ids as id, index (id)}
								<li>
									{#if snake}
										<span class="member">
											{nameById.get(id) ?? '?'}
											{#if index === 0}
												<span class="cap" title={t('picker.captain')}>C</span>
											{/if}
										</span>
									{:else}
										<button
											type="button"
											class="member"
											aria-label={t('picker.release', { name: nameById.get(id) ?? '?' })}
											onclick={() => release(id)}
										>
											{nameById.get(id) ?? '?'}
											<Icon name="close" class="size-3 opacity-60" />
										</button>
									{/if}
								</li>
							{/each}
						</ul>
					</div>
				{/each}
			</div>

			{#if pool.length}
				<div class="pool">
					<div class="phead">
						<span class="blabel" id="pool-label">
							{t('picker.pool')} <span class="tcount">{pool.length}</span>
						</span>
						<div class="sorts" role="group" aria-label={t('picker.sortBy')}>
							{#each sortKeys as key (key)}
								<button
									type="button"
									class="sort"
									class:on={sortBy === key}
									aria-pressed={sortBy === key}
									onclick={() => (sortBy = key)}
								>
									{t(`picker.sort.${key}`)}
								</button>
							{/each}
						</div>
					</div>
					{#if days && hasBothDayTypes(days)}
						<SegmentedControl
							options={dayTypeOptions()}
							value={days.day_type}
							label={t('dayType.label')}
							caption={t('dayType.caption')}
							size="sm"
							onchange={(id) =>
								(chosenDayType = /** @type {import('$lib/types.js').DayType} */ (id))}
						/>
					{/if}
					{#if statsError || positionsError}
						<p class="alert alert-soft alert-warning text-sm">
							{t('picker.statsFailed', { message: statsError || positionsError })}
						</p>
					{/if}
					<ul class="plist" aria-labelledby="pool-label">
						{#each sortedPool as id (id)}
							{@const player = playerById.get(id)}
							{@const row = rows.get(id)}
							{@const stat = statOf(id)}
							<li class="prow">
								<button
									type="button"
									class="pick"
									disabled={!canChoose}
									onclick={() => choose(id)}
								>
									<span class="pline">
										<span class="pname">{player?.name ?? '?'}</span>
										{#each player?.positions ?? [] as code (code)}
											<span class="ptag">
												{t(`position.short.${code}`)}
											</span>
										{/each}
									</span>
									<span class="pline pstats">
										<span class="prate">{formatRate(stat?.win_rate)}</span>
										{#if shownStat}
											<span>
												{stat ? t(`picker.perMatch.${shownStat}`, { n: formatAverage(perMatch(stat, shownStat)) }) : '—'}
											</span>
										{/if}
										<span aria-hidden="true"><FormDots form={row?.recent_form ?? []} /></span>
										<span class="pdays" class:few={fewDays(id)}>
											{#if fewDays(id)}
												<Icon name="warning" class="size-3.5" />
												<span class="sr-only">{t('picker.fewDays', { count: minMatchdays })}</span>
											{/if}
											{t('common.days', { count: row?.matchdays ?? 0 })}
										</span>
									</span>
								</button>
								<button
									type="button"
									class="info"
									aria-label={t('picker.showPlayer', { name: player?.name ?? '?' })}
									onclick={() => openCard(id)}
								>
									<Icon name="info" class="size-5" />
								</button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
		</div>

		<div class="actions">
			<button type="button" class="btn btn-sm" onclick={() => (picker.step = 'setup')}>
				{t('picker.back')}
			</button>
			{#if snake}
				<button
					type="button"
					class="btn btn-sm"
					disabled={drawing || !picker.picks.length}
					onclick={undo}
				>
					<Icon name="restore" class="size-4" />
					{t('picker.undo')}
				</button>
			{/if}
			<button
				type="button"
				class="btn btn-sm btn-primary"
				disabled={!canApply}
				onclick={() => onapply(teams.map((ids) => [...ids]))}
			>
				{t('picker.apply')}
			</button>
		</div>
	{/if}
</div>

<Modal
	bind:this={cardModal}
	title={cardPlayer?.name ?? ''}
	closeLabel={t('common.close')}
	class="max-w-[420px]"
>
	{#if cardPlayer}
		<div class="pcard">
			<div class="chead">
				<Avatar
					name={cardPlayer.name}
					src={ownerPhotoUrl(groupId, cardPlayer.id, cardPlayer.photo_version)}
					size="3.5rem"
				/>
				<div class="flex min-w-0 flex-col gap-1">
					{#if cardPlayer.age !== null}
						<span class="cage">{t('player.age', { count: cardPlayer.age })}</span>
					{/if}
					{#if cardPlayer.positions.length}
						<div class="flex flex-wrap gap-1.5">
							{#each cardPlayer.positions as code (code)}
								<span class="badge badge-soft badge-sm">{t(`position.${code}`)}</span>
							{/each}
						</div>
					{/if}
				</div>
			</div>
			<dl class="cstats">
				<div>
					<dt>{t('metric.win_rate')}</dt>
					<dd>{formatRate(cardStat?.win_rate)}</dd>
				</div>
				{#each sortKeys.slice(1) as key (key)}
					<div>
						<dt>{t(`picker.perMatchLabel.${key}`)}</dt>
						<dd>{cardStat ? formatAverage(perMatch(cardStat, key)) : '—'}</dd>
					</div>
				{/each}
				<div>
					<dt>{t('player.days')}</dt>
					<dd>{cardRow?.matchdays ?? 0}</dd>
				</div>
				<div>
					<dt>{t('metric.titlesGroup')}</dt>
					<dd>{cardRow?.titles ?? 0}</dd>
				</div>
				<div>
					<dt>{t('metric.mvp_count')}</dt>
					<dd>{cardRow?.mvp_count ?? 0}</dd>
				</div>
				<div>
					<dt>{t('picker.form')}</dt>
					<dd><FormDots form={cardRow?.recent_form ?? []} /></dd>
				</div>
			</dl>
			{#if cardId !== null && fewDays(cardId)}
				<p class="cfew">
					<Icon name="warning" class="size-4" />
					{t('picker.fewDays', { count: minMatchdays })}
				</p>
			{/if}
		</div>
	{/if}

	{#snippet footer()}
		{#if cardPlayer}
			<a
				class="btn"
				href={`/groups/${groupId}/players/${cardPlayer.id}`}
				target="_blank"
				rel="noopener"
			>
				{t('picker.fullProfile')}
			</a>
			{#if canChoose && cardId !== null && pool.includes(cardId) && focusTeam !== null}
				<button type="button" class="btn btn-primary" onclick={chooseFromCard}>
					{t('picker.chooseFor', { team: label(focusTeam) })}
				</button>
			{/if}
		{/if}
	{/snippet}
</Modal>

<style>
	.picker {
		display: flex;
		flex-direction: column;
		gap: 16px;
	}
	.modes {
		display: flex;
		gap: 6px;
	}
	.tap {
		min-height: 40px;
	}
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.blabel {
		font-size: 0.72rem;
		font-weight: 600;
		color: color-mix(in oklch, var(--color-base-content) 82%, transparent);
	}
	.roster {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}
	.pchip {
		display: inline-flex;
		align-items: center;
		min-height: 36px;
		padding: 5px 11px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		background: var(--color-base-100);
		color: var(--color-base-content);
		font-size: 0.82rem;
		cursor: pointer;
	}
	.blabels {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		gap: 4px 12px;
	}
	.pchip-wrap {
		display: inline-flex;
	}
	.pchip-wrap .pchip:not(:last-child) {
		border-top-right-radius: 0;
		border-bottom-right-radius: 0;
	}
	.capbtn {
		min-width: 34px;
		min-height: 36px;
		border: 1px solid var(--color-primary);
		border-left: 0;
		border-radius: 0 var(--radius-field) var(--radius-field) 0;
		background: var(--color-base-100);
		color: var(--ink-muted);
		font-size: 0.75rem;
		font-weight: 700;
		cursor: pointer;
	}
	.capbtn.on {
		background: var(--color-primary);
		color: var(--color-primary-content);
	}
	.capbtn:disabled {
		opacity: 0.4;
		cursor: default;
	}
	.pchip.target {
		outline: 2px solid var(--color-primary);
		outline-offset: 1px;
	}
	.tiphint {
		font-size: 0.7rem;
		color: var(--ink-muted);
	}
	.pchip.on {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
		color: var(--ink-primary);
		font-weight: 600;
	}
	.pchip:disabled {
		opacity: 0.5;
		cursor: default;
	}
	.tcount {
		display: inline-grid;
		place-items: center;
		min-width: 1.5em;
		height: 1.5em;
		margin-left: 2px;
		padding: 0 0.4em;
		border-radius: 999px;
		background: color-mix(in oklch, var(--color-base-content) 10%, transparent);
		font-size: 0.7rem;
		font-variant-numeric: tabular-nums;
	}
	.turn {
		display: flex;
		align-items: center;
		gap: 10px;
		font-size: 1.25rem;
		font-weight: 700;
	}
	.board {
		display: flex;
		flex-direction: column;
		gap: 16px;
	}
	@media (min-width: 900px) {
		.board {
			display: grid;
			grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
			align-items: start;
		}
		.board.solo {
			grid-template-columns: minmax(0, 1fr);
		}
		.board .teams {
			position: sticky;
			top: 80px;
			order: 2;
		}
	}
	.pool {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.phead {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
	}
	.sorts {
		display: inline-flex;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
	}
	.sort {
		min-height: 32px;
		padding: 0 10px;
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		font-size: 0.78rem;
		cursor: pointer;
	}
	.sort + .sort {
		border-left: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
	}
	.sort.on {
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
		color: var(--ink-primary);
		font-weight: 600;
	}
	.plist {
		display: flex;
		flex-direction: column;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 14%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
	}
	.prow {
		display: flex;
		align-items: stretch;
	}
	.prow + .prow {
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 10%, transparent);
	}
	.pick {
		display: flex;
		flex: 1;
		flex-wrap: wrap;
		align-items: center;
		gap: 2px 10px;
		min-width: 0;
		padding: 5px 6px 5px 9px;
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		text-align: left;
		cursor: pointer;
	}
	.pick:hover:not(:disabled) {
		background: color-mix(in oklch, var(--color-base-content) 5%, transparent);
	}
	.pick:disabled {
		cursor: default;
	}
	.pline {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 4px 8px;
	}
	.pname {
		font-size: 0.92rem;
		font-weight: 700;
	}
	.ptag {
		padding: 0 5px;
		border-radius: 4px;
		background: color-mix(in oklch, var(--color-base-content) 9%, transparent);
		font-size: 0.68rem;
		font-weight: 700;
		line-height: 1.5;
		color: var(--ink-muted);
	}
	.pstats {
		flex: 1 0 auto;
		justify-content: flex-end;
		font-size: 0.8rem;
		color: var(--ink-muted);
		font-variant-numeric: tabular-nums;
	}
	.prate {
		min-width: 3ch;
		font-weight: 700;
		color: var(--color-base-content);
	}
	.pdays {
		display: inline-flex;
		align-items: center;
		gap: 3px;
		margin-left: auto;
	}
	.pdays.few,
	.cfew {
		color: var(--color-warning);
	}
	.cfew {
		display: flex;
		align-items: center;
		gap: 6px;
		font-size: 0.8rem;
	}
	.info {
		display: grid;
		place-items: center;
		width: 44px;
		background: none;
		border: 0;
		color: var(--ink-muted);
		cursor: pointer;
	}
	.info:hover {
		color: var(--color-base-content);
	}
	.tsum {
		display: flex;
		flex-wrap: wrap;
		gap: 2px 8px;
		padding: 0 4px;
		font-size: 0.74rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
	}
	.tlines {
		display: flex;
		flex-wrap: wrap;
		gap: 2px;
		padding: 0 4px 2px;
	}
	.tline {
		padding: 0 3px;
		border: 1px solid transparent;
		border-radius: 4px;
		background: color-mix(in oklch, var(--color-base-content) 9%, transparent);
		font-size: 0.62rem;
		font-weight: 700;
		line-height: 1.5;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.tline.zero {
		border-style: dashed;
		border-color: color-mix(in oklch, var(--color-base-content) 30%, transparent);
		background: none;
		color: var(--ink-muted);
	}
	.pcard {
		display: flex;
		flex-direction: column;
		gap: 14px;
	}
	.chead {
		display: flex;
		align-items: center;
		gap: 14px;
	}
	.cage {
		font-size: 0.86rem;
		color: var(--ink-muted);
	}
	.cstats {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
		gap: 10px;
	}
	.cstats dt {
		font-size: 0.72rem;
		color: var(--ink-muted);
	}
	.cstats dd {
		font-size: 1.05rem;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}
	.teams {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
		gap: 6px;
	}
	.team {
		position: relative;
		display: flex;
		flex-direction: column;
		gap: 4px;
		padding: 8px 4px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 14%, transparent);
		border-radius: var(--radius-field);
		transition:
			border-color 0.1s,
			background-color 0.1s;
	}
	.team.sel,
	.team.now {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 10%, transparent);
	}
	.thead {
		display: flex;
		align-items: center;
		gap: 4px;
		min-height: 32px;
		padding: 0 2px;
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		font-size: 0.86rem;
		text-align: left;
	}
	button.thead {
		cursor: pointer;
	}
	button.thead::after {
		content: '';
		position: absolute;
		inset: 0;
		border-radius: inherit;
	}
	.tname {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 0.82rem;
		font-weight: 700;
	}
	.seat {
		position: absolute;
		top: -9px;
		right: 8px;
		padding: 0 6px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 14%, transparent);
		border-radius: 999px;
		background: var(--color-base-100);
		font-size: 0.7rem;
		font-weight: 700;
		line-height: 18px;
		color: var(--ink-muted);
		font-variant-numeric: tabular-nums;
	}
	.members {
		position: relative;
		display: flex;
		flex-direction: column;
		gap: 2px;
	}
	.member {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
		width: 100%;
		min-height: 30px;
		padding: 2px 4px;
		border-radius: var(--radius-field);
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		font-size: 0.86rem;
		text-align: left;
	}
	button.member {
		cursor: pointer;
	}
	button.member:hover {
		background: color-mix(in oklch, var(--color-base-content) 6%, transparent);
	}
	.cap {
		display: inline-grid;
		place-items: center;
		width: 1.4em;
		height: 1.4em;
		border-radius: 999px;
		background: var(--color-primary);
		color: var(--color-primary-content);
		font-size: 0.66rem;
		font-weight: 700;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		justify-content: flex-end;
		gap: 8px;
	}
</style>
