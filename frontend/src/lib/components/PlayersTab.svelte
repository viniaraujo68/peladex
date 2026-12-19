<script>
	import PlayerComparisons from './PlayerComparisons.svelte';
	import PlayerGoalkeepers, { GOALKEEPER_IDS } from './PlayerGoalkeepers.svelte';
	import PlayerLeaders from './PlayerLeaders.svelte';
	import PlayerStreaks, { STREAK_IDS } from './PlayerStreaks.svelte';

	/**
	 * @type {{
	 *   stats: import('$lib/types.js').Stats,
	 *   evolution: import('$lib/types.js').Evolution,
	 *   view: ReturnType<typeof import('$lib/groupView.svelte.js').createGroupView<any>>,
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let { stats, evolution, view, playerHref } = $props();

	const streakFocused = $derived(STREAK_IDS.includes(view.focus ?? ''));
	const goalkeepersFocused = $derived(GOALKEEPER_IDS.includes(view.focus ?? ''));
</script>

<div class="flex flex-col gap-4">
	{#if !streakFocused && !goalkeepersFocused}
		<PlayerLeaders
			ranking={stats.ranking}
			previousRanking={stats.previous_ranking}
			minQualifyingMatchdays={stats.min_qualifying_matchdays}
			coverage={stats.coverage}
			{playerHref}
			focus={view.focus}
			unit={view.unit}
			onFocus={view.setFocus}
		/>
	{/if}
	{#if !view.focus || streakFocused}
		<PlayerStreaks
			ranking={stats.ranking}
			minQualifyingMatchdays={stats.min_qualifying_matchdays}
			{playerHref}
			focus={view.focus}
			onFocus={view.setFocus}
		/>
	{/if}
	{#if !view.focus || goalkeepersFocused}
		<PlayerGoalkeepers
			ranking={stats.ranking}
			{playerHref}
			focus={view.focus}
			onFocus={view.setFocus}
		/>
	{/if}
	{#if !view.focus}
		<PlayerComparisons
			{evolution}
			minQualifyingMatchdays={stats.min_qualifying_matchdays}
			unit={view.unit}
		/>
	{/if}
</div>
