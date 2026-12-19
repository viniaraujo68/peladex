<script>
	import { withPresence } from '$lib/presence.js';
	import CombosTab from './CombosTab.svelte';
	import GroupStats from './GroupStats.svelte';
	import PlayersTab from './PlayersTab.svelte';
	import RankingTab from './RankingTab.svelte';
	import TimelineCharts from './TimelineCharts.svelte';

	/**
	 * @type {{
	 *   view: ReturnType<typeof import('$lib/groupView.svelte.js').createGroupView<any>>,
	 *   stats: import('$lib/types.js').Stats,
	 *   evolution: import('$lib/types.js').Evolution,
	 *   timeline: import('$lib/types.js').Timeline|null,
	 *   comboRoot: string,
	 *   comboAccess?: string,
	 *   players: { id: number, name: string, photoUrl: string|null }[],
	 *   period: import('$lib/period.js').Period,
	 *   matchdayType: import('$lib/types.js').MatchdayType|null,
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let {
		view,
		stats,
		evolution,
		timeline,
		comboRoot,
		comboAccess,
		players,
		period,
		matchdayType,
		playerHref
	} = $props();

	const ranked = $derived(withPresence(stats, view.presence));
</script>

{#if view.tab === 'ranking'}
	<RankingTab stats={ranked} {view} {playerHref} />
{:else if view.tab === 'players'}
	<PlayersTab stats={ranked} {evolution} {view} {players} {playerHref} />
{:else if view.tab === 'combos'}
	<CombosTab
		root={comboRoot}
		access={comboAccess}
		ranking={ranked.ranking}
		{players}
		{period}
		{matchdayType}
		{playerHref}
	/>
{:else if view.tab === 'stats'}
	<div class="flex flex-col gap-4">
		<GroupStats {stats} />
		{#if timeline}
			<TimelineCharts {timeline} />
		{/if}
	</div>
{/if}
