<script>
	import { formatNumber, formatRate } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { getTracking } from '$lib/tracking.svelte.js';

	/** @type {{ stats: import('$lib/types.js').Stats }} */
	let { stats } = $props();

	const tracking = getTracking();

	/** @param {number} total @param {number} count */
	const average = (total, count) => (count ? total / count : 0);

	/** @param {string} text */
	const unbroken = (text) => text.replaceAll(' ', '\u00a0');

	/** @param {number} total @param {number} [matchdays] */
	const perDay = (total, matchdays = stats.total_matchdays) =>
		t('player.perDay', { value: formatNumber(average(total, matchdays)) });

	const tiles = $derived([
		{ id: 'matchdays', label: t('records.totalMatchdays'), value: String(stats.total_matchdays) },
		{
			id: 'matches',
			label: t('records.totalMatches'),
			value: String(stats.total_matches),
			details: [perDay(stats.total_matches)]
		},
		{
			id: 'goals',
			label: t('records.totalGoals'),
			value: String(stats.total_goals),
			details: [
				t('player.perMatch', { value: formatNumber(average(stats.total_goals, stats.total_matches)) }),
				perDay(stats.total_goals)
			]
		},
		...(tracking.trackScorers && tracking.trackAssists
			? [
					{
						id: 'assists',
						label: t('records.totalAssists'),
						value: String(stats.total_assists),
						details: [perDay(stats.total_assists, stats.coverage.assist_matchdays)]
					}
				]
			: []),
		{ id: 'draws', label: t('stats.drawRate'), value: formatRate(stats.draw_rate) }
	]);
</script>

<div class="tiles">
	{#each tiles as tile (tile.id)}
		<div class="card flex flex-col gap-1 bg-base-100 p-4">
			<span class="tl">{tile.label}</span>
			<span class="tv">{tile.value}</span>
			{#if tile.details}
				<span class="td">{tile.details.map(unbroken).join(', ')}</span>
			{/if}
		</div>
	{/each}
</div>

<style>
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
		gap: 12px;
	}
	.tl {
		font-size: 0.6875rem;
		font-weight: 500;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.td {
		font-size: 0.78rem;
		color: var(--ink-muted);
		font-variant-numeric: tabular-nums;
	}
	.tv {
		font-size: 1.4rem;
		font-weight: 600;
		letter-spacing: -0.02em;
		font-variant-numeric: tabular-nums;
	}
</style>
