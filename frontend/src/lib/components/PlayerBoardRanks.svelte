<script>
	import { page } from '$app/state';
	import { playerBoards, rankBoard, scoresOnBoard } from '$lib/boards.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { parseUnit } from '$lib/metrics.js';
	import { presenceParam, withPresence } from '$lib/presence.js';
	import { coverageTracking } from '$lib/tracking.svelte.js';

	/**
	 * @type {{
	 *   stats: import('$lib/types.js').Stats,
	 *   playerId: number,
	 *   boardHref: (board: string) => string
	 * }}
	 */
	let { stats, playerId, boardHref } = $props();

	const SHOWN = 6;

	const dayView = getMatchdayTypeView();
	const presence = $derived(presenceParam(page.url.searchParams));
	const ranked = $derived(withPresence(stats, presence));

	const boards = $derived(
		playerBoards({
			ranking: ranked.ranking,
			coverage: ranked.coverage,
			minimum: ranked.min_qualifying_matchdays,
			presence,
			unit: visibleUnit(parseUnit(page.url.searchParams.get('per')), dayView.single),
			tracking: coverageTracking(ranked.coverage)
		})
	);

	const ranks = $derived(
		boards
			.filter((board) => board.section !== 'streaks')
			.flatMap((board) => {
				const entry = rankBoard(board, ranked.ranking, localeTag()).ranked.find(
					({ row }) => row.player_id === playerId
				);
				if (!entry || entry.rank === null) return [];
				if (!scoresOnBoard(board, entry.row)) return [];
				return [{ board, rank: entry.rank, value: board.display(entry.row) }];
			})
			.sort((a, b) => a.rank - b.rank)
			.filter(
				(entry, index, all) =>
					!entry.board.variant ||
					all.findIndex((other) => other.board.variant?.group === entry.board.variant?.group) ===
						index
			)
			.slice(0, SHOWN)
	);
</script>

{#if ranks.length}
	<section class="ranks">
		<h3 class="title">{t('player.boardRanks')}</h3>
		<ul class="entries">
			{#each ranks as { board, rank, value } (board.id)}
				<li>
					<a class="entry" href={boardHref(board.id)}>
						<span class="rank" data-top={rank <= 3}>{t('player.rankShort', { rank })}</span>
						<span class="what">
							<span class="board">{board.title}</span>
							<span class="value">{value}</span>
						</span>
					</a>
				</li>
			{/each}
		</ul>
	</section>
{/if}

<style>
	.ranks {
		display: flex;
		flex-direction: column;
		gap: 10px;
		padding: 14px 16px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-box);
		background: var(--color-base-100);
	}
	.title {
		font-size: 0.86rem;
		font-weight: 600;
	}
	.entries {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(190px, 100%), 1fr));
		gap: 8px;
	}
	.entry {
		display: flex;
		align-items: center;
		gap: 10px;
		height: 100%;
		padding: 8px 10px;
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-base-content) 4%, transparent);
	}
	.entry:hover {
		background: color-mix(in oklch, var(--color-primary) 10%, transparent);
	}
	.rank {
		min-width: 2.2em;
		font-size: 1.15rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
		color: var(--ink-muted);
	}
	.rank[data-top='true'] {
		color: var(--ink-primary);
	}
	.what {
		display: flex;
		flex-direction: column;
		min-width: 0;
	}
	.board {
		font-size: 0.72rem;
		line-height: 1.25;
		overflow-wrap: anywhere;
		color: var(--ink-muted);
	}
	.value {
		font-size: 0.86rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
	}
</style>
