<script>
	import { page } from '$app/state';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { matchdayTypeQuery } from '$lib/matchdayType.js';
	import { readIdListParam, replaceParams, sidesParams } from '$lib/groupView.svelte.js';
	import { errorMessage, get, post } from '$lib/http.js';
	import { t } from '$lib/i18n.svelte.js';
	import { periodQuery } from '$lib/period.js';
	import { clampMinMatchdays } from './MinMatchdaysField.svelte';
	import PairLeaderboard from './PairLeaderboard.svelte';
	import PlayerCompare, { MAX_SIDE } from './PlayerCompare.svelte';
	import RivalryBoard from './RivalryBoard.svelte';

	/**
	 * @type {{
	 *   root: string,
	 *   access?: string,
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   players: { id: number, name: string }[],
	 *   period: { from: string, to: string },
	 *   matchdayType: import('$lib/matchdayType.js').MatchdayType|null,
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let { root, access = '', ranking, players, period, matchdayType, playerHref } = $props();

	const DEFAULT_MIN_MATCHDAYS = 3;

	let top = $state(/** @type {HTMLElement|undefined} */ (undefined));
	let pairs = $state(/** @type {import('$lib/types.js').PairLeaderboard|null} */ (null));
	let rivalries = $state(/** @type {import('$lib/types.js').RivalryBoard|null} */ (null));

	const known = $derived(
		new Set([...players.map((p) => p.id), ...ranking.map((r) => r.player_id)])
	);
	const a = $derived(
		readIdListParam(page.url.searchParams, 'a')
			.filter((id) => known.has(id))
			.slice(0, MAX_SIDE)
	);
	const b = $derived(
		readIdListParam(page.url.searchParams, 'b')
			.filter((id) => known.has(id) && !a.includes(id))
			.slice(0, MAX_SIDE)
	);

	$effect(() => {
		if (known.size === 0) return;
		const clean = sidesParams({ a, b });
		const params = page.url.searchParams;
		if (clean.a !== params.get('a') || clean.b !== params.get('b')) replaceParams(clean);
	});
	const minMatchdays = $derived(
		clampMinMatchdays(page.url.searchParams.get('min_matchdays'), DEFAULT_MIN_MATCHDAYS)
	);

	const accessSuffix = $derived(access ? `?${access}` : '');
	const boardQuery = $derived(
		[access, periodQuery(period), matchdayTypeQuery(matchdayType), `min_matchdays=${minMatchdays}`]
			.filter(Boolean)
			.join('&')
	);

	$effect(() => {
		const query = boardQuery;
		let current = true;
		Promise.all([get(`${root}/pairs?${query}`), get(`${root}/rivalries?${query}`)])
			.then(([p, r]) => {
				if (current) [pairs, rivalries] = [p, r];
			})
			.catch((e) => {
				if (current) toast.error(t('group.refreshFailed', { message: errorMessage(e) }));
			});
		return () => {
			current = false;
		};
	});

	/** @param {import('$lib/types.js').ComboRequest} body */
	const runCombo = (body) => post(`${root}/combo${accessSuffix}`, { ...body, matchday_type: matchdayType });

	/** @param {number} value */
	const setMinMatchdays = (value) =>
		replaceParams({ min_matchdays: value === DEFAULT_MIN_MATCHDAYS ? null : String(value) });

	/** @param {{ a: number[], b: number[] }} sides */
	const setSides = (sides) => replaceParams(sidesParams(sides));

	/** @param {{ a: number[], b: number[] }} sides */
	async function show(sides) {
		await setSides(sides);
		top?.scrollIntoView({ behavior: 'smooth', block: 'start' });
	}
</script>

<div class="flex flex-col gap-4">
	<div bind:this={top}>
		<PlayerCompare {ranking} {players} {a} {b} {period} onPick={setSides} {runCombo} {playerHref} />
	</div>
	{#if pairs || rivalries}
		<div class="boards">
			{#if pairs}
				<PairLeaderboard board={pairs} onMinMatchdays={setMinMatchdays} {playerHref} onCompare={show} />
			{/if}
			{#if rivalries}
				<RivalryBoard board={rivalries} onMinMatchdays={setMinMatchdays} {playerHref} onCompare={show} />
			{/if}
		</div>
	{/if}
</div>

<style>
	.boards {
		display: grid;
		grid-template-columns: repeat(auto-fit, var(--split-track));
		align-items: start;
		gap: 16px;
	}
	.boards > :global(*) {
		min-width: 0;
	}
</style>
