<script module>
	/**
	 * @typedef {{
	 *   step: 'setup'|'pick',
	 *   mode: 'free'|'snake',
	 *   presentIds: number[],
	 *   teamCount: number,
	 *   captainIds: number[],
	 *   order: number[],
	 *   picks: number[],
	 *   freeTeams: number[][]
	 * }} PickerState
	 */

	const MAX_TEAMS = 20;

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
		const teamCount = Math.min(MAX_TEAMS, Math.max(2, teams.length));
		return {
			step: 'setup',
			mode: 'free',
			presentIds: teams.flat(),
			teamCount,
			captainIds: [],
			order: [],
			picks: [],
			freeTeams: fit(teams, teamCount)
		};
	}

	/** @param {any} raw @param {Set<number>} knownIds @returns {PickerState|null} */
	export function restorePicker(raw, knownIds) {
		if (!raw || typeof raw !== 'object') return null;
		const teamCount = Math.min(MAX_TEAMS, Math.max(2, Number(raw.teamCount) || 2));
		const presentIds = [...new Set(ids(raw.presentIds))].filter((id) => knownIds.has(id));
		const present = new Set(presentIds);
		const captainIds = [...new Set(ids(raw.captainIds))].filter((id) => present.has(id));
		const order = ids(raw.order);
		const drawn =
			captainIds.length >= 2 &&
			order.length === captainIds.length &&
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
		return {
			step: raw.step === 'pick' ? 'pick' : 'setup',
			mode: raw.mode === 'snake' ? 'snake' : 'free',
			presentIds,
			teamCount,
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
	import { tick } from 'svelte';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { fold } from '$lib/fold.js';
	import Icon from './Icon.svelte';
	import TeamCrest from './TeamCrest.svelte';

	/**
	 * @type {{
	 *   picker: PickerState,
	 *   players: import('$lib/types.js').Player[],
	 *   teamLook: (index: number) => { name: string, color: string },
	 *   onapply: (teams: number[][]) => unknown,
	 *   oncancel: () => void
	 * }}
	 */
	let { picker = $bindable(), players, teamLook, onapply, oncancel } = $props();

	let query = $state('');
	let activeTeam = $state(0);
	let spotlight = $state(/** @type {number|null} */ (null));
	/** @type {HTMLElement|undefined} */
	let root = $state();
	/** @type {ReturnType<typeof setInterval>|undefined} */
	let drawTimer;

	$effect(() => () => clearInterval(drawTimer));

	const nameById = $derived(new Map(players.map((p) => [p.id, p.name])));
	const byName = (/** @type {number} */ a, /** @type {number} */ b) =>
		(nameById.get(a) ?? '').localeCompare(nameById.get(b) ?? '', localeTag());

	const present = $derived(new Set(picker.presentIds));
	const presentSorted = $derived([...picker.presentIds].sort(byName));
	const shownPlayers = $derived.by(() => {
		const folded = fold(query);
		return folded ? players.filter((p) => fold(p.name).includes(folded)) : players;
	});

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
	const canStart = $derived(snake ? picker.captainIds.length >= 2 : picker.presentIds.length > 0);
	const canApply = $derived(!drawing && teams.filter((ids) => ids.length).length >= 2);
	const maxTeams = $derived(Math.min(MAX_TEAMS, Math.max(2, picker.presentIds.length)));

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

	/** @param {number} delta */
	function bumpTeams(delta) {
		const count = Math.min(maxTeams, Math.max(2, picker.teamCount + delta));
		picker.teamCount = count;
		picker.freeTeams = fit(picker.freeTeams, count);
		activeTeam = Math.min(activeTeam, count - 1);
	}

	async function start() {
		if (snake && picker.order.length !== picker.captainIds.length) draw();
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
			<label class="blabel" for="picker-search">
				{t('picker.present', { n: picker.presentIds.length })}
			</label>
			<label class="input w-full">
				<Icon name="search" class="size-4 opacity-60" />
				<input
					id="picker-search"
					type="search"
					class="grow"
					placeholder={t('picker.search')}
					bind:value={query}
					autocapitalize="none"
					autocomplete="off"
					enterkeyhint="done"
				/>
			</label>
			<div class="roster">
				{#each shownPlayers as player (player.id)}
					<button
						type="button"
						class="pchip"
						class:on={present.has(player.id)}
						aria-pressed={present.has(player.id)}
						onclick={() => togglePresent(player.id)}
					>
						{player.name}
					</button>
				{/each}
			</div>
		</div>

		{#if snake}
			<div class="block">
				<span class="blabel" id="captains-label">
					{t('picker.captains', { n: picker.captainIds.length })}
				</span>
				<div class="roster" role="group" aria-labelledby="captains-label">
					{#each presentSorted as id (id)}
						<button
							type="button"
							class="pchip"
							class:on={picker.captainIds.includes(id)}
							aria-pressed={picker.captainIds.includes(id)}
							onclick={() => toggleCaptain(id)}
						>
							{nameById.get(id) ?? '?'}
						</button>
					{/each}
				</div>
			</div>
		{:else}
			<div class="block">
				<span class="blabel" id="team-count-label">{t('picker.teamCount')}</span>
				<div class="stepper" role="group" aria-labelledby="team-count-label">
					<button
						type="button"
						class="stepbtn"
						aria-label="-"
						disabled={picker.teamCount <= 2}
						onclick={() => bumpTeams(-1)}>−</button
					>
					<span class="count">{picker.teamCount}</span>
					<button
						type="button"
						class="stepbtn"
						aria-label="+"
						disabled={picker.teamCount >= maxTeams}
						onclick={() => bumpTeams(1)}>+</button
					>
				</div>
			</div>
		{/if}

		<div class="actions">
			<button type="button" class="btn btn-sm" onclick={oncancel}>{t('common.cancel')}</button>
			<button type="button" class="btn btn-sm btn-primary" disabled={!canStart} onclick={start}>
				{snake && picker.order.length !== picker.captainIds.length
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

		{#if pool.length}
			<div class="block">
				<span class="blabel" id="pool-label">{t('picker.pool', { n: pool.length })}</span>
				<div class="roster" role="group" aria-labelledby="pool-label">
					{#each pool as id (id)}
						<button
							type="button"
							class="pchip big"
							disabled={snake && turn === null}
							onclick={() => choose(id)}
						>
							{nameById.get(id) ?? '?'}
						</button>
					{/each}
				</div>
			</div>
		{/if}

		<div class="teams">
			{#each teams as ids, team (team)}
				{@const look = teamLook(team)}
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

<style>
	.picker {
		display: flex;
		flex-direction: column;
		gap: 16px;
		scroll-margin-top: 80px;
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
	.pchip.on {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
		color: var(--ink-primary);
		font-weight: 600;
	}
	.pchip.big {
		min-height: 40px;
		font-size: 0.9rem;
		font-weight: 600;
	}
	.pchip:disabled {
		opacity: 0.5;
		cursor: default;
	}
	.stepper {
		display: inline-flex;
		align-items: center;
		align-self: flex-start;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
	}
	.stepbtn {
		width: 40px;
		height: 40px;
		background: none;
		border: 0;
		color: inherit;
		font-size: 1.1rem;
		cursor: pointer;
	}
	.stepbtn:disabled {
		opacity: 0.35;
		cursor: default;
	}
	.count {
		min-width: 2ch;
		text-align: center;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}
	.turn {
		display: flex;
		align-items: center;
		gap: 10px;
		font-size: 1.25rem;
		font-weight: 700;
	}
	.teams {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
		gap: 8px;
	}
	.team {
		position: relative;
		display: flex;
		flex-direction: column;
		gap: 4px;
		padding: 8px 6px;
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
		gap: 5px;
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
