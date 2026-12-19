<script>
	import { untrack } from 'svelte';
	import { BOARD_SECTIONS, playerBoards } from '$lib/boards.js';
	import { t } from '$lib/i18n.svelte.js';
	import { getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { minimumMatchdays } from '$lib/presence.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import PlayerBoards from './PlayerBoards.svelte';
	import PlayerComparisons from './PlayerComparisons.svelte';

	/**
	 * @type {{
	 *   stats: import('$lib/types.js').Stats,
	 *   evolution: import('$lib/types.js').Evolution,
	 *   view: ReturnType<typeof import('$lib/groupView.svelte.js').createGroupView<any>>,
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let { stats, evolution, view, playerHref } = $props();

	const tracking = getTracking();
	const dayView = getMatchdayTypeView();
	const unit = $derived(visibleUnit(view.unit, dayView.single));

	const boards = $derived(
		playerBoards({
			ranking: stats.ranking,
			coverage: stats.coverage,
			minimum: stats.min_qualifying_matchdays,
			presence: view.presence,
			unit,
			tracking
		})
	);
	const previousBoards = $derived(
		playerBoards({
			ranking: stats.previous_ranking,
			coverage: stats.previous_coverage,
			minimum: minimumMatchdays(stats.total_matchdays - 1, view.presence),
			presence: view.presence,
			unit,
			tracking
		})
	);

	const focused = $derived(boards.find((board) => board.id === view.focus) ?? null);

	$effect(() => {
		if (view.focus && !focused) untrack(() => view.setFocus(null));
	});
</script>

<div class="flex flex-col gap-4">
	{#if stats.ranking.length === 0}
		<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">
			{t('ranking.empty')}
		</div>
	{:else}
		{#each BOARD_SECTIONS as section (section)}
			{#if !focused || focused.section === section}
				<PlayerBoards
					label={t(`${section}.title`)}
					titled={section !== 'leaders'}
					backLabel={t(`${section}.back`)}
					boards={boards.filter((board) => board.section === section)}
					previousBoards={previousBoards.filter((board) => board.section === section)}
					ranking={stats.ranking}
					previousRanking={stats.previous_ranking}
					{playerHref}
					focus={focused?.id ?? null}
					onFocus={view.setFocus}
				/>
			{/if}
		{/each}
	{/if}
	{#if !focused}
		<PlayerComparisons
			{evolution}
			minQualifyingMatchdays={stats.min_qualifying_matchdays}
			unit={view.unit}
		/>
	{/if}
</div>
