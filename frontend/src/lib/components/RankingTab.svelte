<script>
	import RankingTable from './RankingTable.svelte';

	/**
	 * @type {{
	 *   stats: import('$lib/types.js').Stats,
	 *   view: ReturnType<typeof import('$lib/groupView.svelte.js').createGroupView<any>>,
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let { stats, view, playerHref } = $props();
</script>

<div class="card bg-base-100 p-3 sm:p-5">
	<RankingTable
		ranking={stats.ranking}
		previousRanking={stats.previous_ranking}
		{playerHref}
		unit={view.unit}
		sort={view.sort}
		onSort={view.setSort}
		filtersFor={view.filtersFor}
		onFilters={view.setFilters}
	/>
</div>
