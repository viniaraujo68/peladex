<script>
	import { page } from '$app/state';
	import { playerBoards, rankBoard } from '$lib/boards.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { parseUnit } from '$lib/metrics.js';
	import { presenceParam, withPresence } from '$lib/presence.js';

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
			tracking: {
				trackScorers: ranked.coverage.scorer_matchdays > 0,
				trackAssists: ranked.coverage.assist_matchdays > 0
			}
		})
	);

	const standings = $derived(
		boards
			.filter((board) => board.section !== 'streaks')
			.flatMap((board) => {
				const entry = rankBoard(board, ranked.ranking, localeTag()).ranked.find(
					({ row }) => row.player_id === playerId
				);
				if (!entry || entry.rank === null) return [];
				if (!board.lowerWins && (board.value(entry.row) ?? 0) <= 0) return [];
				return [{ board, rank: entry.rank, value: board.display(entry.row) }];
			})
			.filter(
				(standing, index, all) =>
					!standing.board.variant ||
					all.findIndex((other) => other.board.variant?.group === standing.board.variant?.group) ===
						index
			)
			.sort((a, b) => a.rank - b.rank)
			.slice(0, SHOWN)
	);
</script>

{#if standings.length}
	<section class="standings">
		<h3 class="stitle">{t('player.standings')}</h3>
		<ul class="entries">
			{#each standings as { board, rank, value } (board.id)}
				<li>
					<a class="standing" href={boardHref(board.id)}>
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
	.standings {
		display: flex;
		flex-direction: column;
		gap: 10px;
		padding: 14px 16px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-box);
		background: var(--color-base-100);
	}
	.stitle {
		font-size: 0.86rem;
		font-weight: 600;
	}
	.entries {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(190px, 100%), 1fr));
		gap: 8px;
	}
	.standing {
		display: flex;
		align-items: center;
		gap: 10px;
		height: 100%;
		padding: 8px 10px;
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-base-content) 4%, transparent);
	}
	.standing:hover {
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
