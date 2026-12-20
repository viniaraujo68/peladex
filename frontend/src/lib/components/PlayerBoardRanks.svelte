<script>
	import { t } from '$lib/i18n.svelte.js';

	/**
	 * @type {{
	 *   ranks: ReturnType<typeof import('$lib/boards.js').playerBoardRanks>,
	 *   boardHref: (board: string) => string
	 * }}
	 */
	let { ranks, boardHref } = $props();
</script>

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

<style>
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
