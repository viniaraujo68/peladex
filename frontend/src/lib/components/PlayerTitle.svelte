<script>
	import { page } from '$app/state';
	import { formatRate } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { presenceParam, winRateRank, withPresence } from '$lib/presence.js';
	import PlayerCard from './PlayerCard.svelte';
	import RankMove from './RankMove.svelte';

	/**
	 * @type {{
	 *   name: string,
	 *   summary: import('$lib/types.js').PlayerRow,
	 *   stats: import('$lib/types.js').Stats,
	 *   age?: number|null,
	 *   positions?: string[],
	 *   photoUrl?: string|null
	 * }}
	 */
	let { name, summary, stats, age = null, positions = [], photoUrl = null } = $props();

	const ranked = $derived(withPresence(stats, presenceParam(page.url.searchParams)));
	const rank = $derived(winRateRank(ranked.ranking, summary.player_id));
	const previousRank = $derived(winRateRank(ranked.previous_ranking, summary.player_id));
	const qualified = $derived(summary.matchdays >= ranked.min_qualifying_matchdays);
</script>

<div class="head">
	<div class="title">
		<PlayerCard {name} {age} {positions} {photoUrl} />
		{#if summary.matchdays > 0}
			<dl class="strip">
				<div class="cell">
					<dt>{t('ranking.winRate')}</dt>
					<dd class="primary">{formatRate(summary.win_rate)}</dd>
				</div>
				{#if rank !== null}
					<div class="cell">
						<dt>{t('tab.ranking')}</dt>
						<dd>
							{t('player.rankShort', { rank })}
							<RankMove {rank} previous={previousRank} />
						</dd>
					</div>
				{/if}
				<div class="cell">
					<dt>{t('ranking.matchdays')}</dt>
					<dd>{summary.matchdays}</dd>
				</div>
			</dl>
		{/if}
	</div>
	{#if summary.matchdays > 0 && !qualified}
		<p class="note">{t('player.notQualified')}</p>
	{/if}
</div>

<style>
	.head {
		display: flex;
		flex-direction: column;
		gap: 6px;
		margin-bottom: 16px;
	}
	.title {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 14px 24px;
	}
	.strip {
		display: flex;
		gap: 8px;
	}
	.cell {
		display: flex;
		flex-direction: column;
		min-width: 84px;
		padding: 8px 14px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-box);
		background: var(--color-base-100);
	}
	dt {
		font-size: 0.66rem;
		font-weight: 500;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	dd {
		font-size: 1.3rem;
		font-weight: 600;
		letter-spacing: -0.02em;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	dd.primary {
		color: var(--ink-primary);
	}
	.note {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	@media (max-width: 640px) {
		.strip {
			width: 100%;
		}
		.cell {
			flex: 1;
			min-width: 0;
		}
	}
</style>
