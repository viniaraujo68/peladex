<script module>
	export const GOALKEEPERS_FOCUS = /** @type {string} */ ('goalkeepers');
</script>

<script>
	import { Select } from '@viniaraujo68/plinth/components';
	import { competitionRanks } from '@viniaraujo68/plinth/table';
	import { fold } from '$lib/fold.js';
	import { formatAverage, formatRate } from '$lib/format.svelte.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import FocusView from './FocusView.svelte';
	import LeaderBoardCard from './LeaderBoardCard.svelte';

	/**
	 * @type {{
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   playerHref: (playerId: number) => string,
	 *   focus: string|null,
	 *   onFocus: (id: string|null) => void
	 * }}
	 */
	let { ranking, playerHref, focus, onFocus } = $props();

	/** @typedef {import('$lib/types.js').Goalkeeping} Goalkeeping */
	/**
	 * @typedef {{
	 *   row: import('$lib/types.js').PlayerRow,
	 *   keeper: Goalkeeping,
	 *   rank: number|null
	 * }} Entry
	 */
	/** @typedef {'conceded'|'matches'|'cleanSheets'|'winRate'} SortId */

	const PREVIEW_COUNT = 5;

	/**
	 * @type {Record<SortId, {
	 *   label: string,
	 *   value: (keeper: Goalkeeping) => number,
	 *   lowerWins?: boolean
	 * }>}
	 */
	const SORTS = {
		conceded: {
			label: 'goalkeepers.sortConceded',
			value: (keeper) => keeper.goals_conceded_per_match,
			lowerWins: true
		},
		matches: { label: 'goalkeepers.sortMatches', value: (keeper) => keeper.matches },
		cleanSheets: { label: 'goalkeepers.sortCleanSheets', value: (keeper) => keeper.clean_sheet_rate },
		winRate: { label: 'goalkeepers.sortWinRate', value: (keeper) => keeper.win_rate }
	};

	let sortId = $state(/** @type {SortId} */ ('conceded'));
	let query = $state('');

	const sort = $derived(SORTS[sortId]);
	const sortOptions = $derived(
		/** @type {SortId[]} */ (Object.keys(SORTS)).map((id) => ({
			value: id,
			label: t(SORTS[id].label)
		}))
	);

	/** @param {(typeof SORTS)[SortId]} spec @returns {Entry[]} */
	function ranked({ value, lowerWins }) {
		const direction = lowerWins ? 1 : -1;
		const keepers = ranking
			.filter((row) => row.goalkeeping)
			.map((row) => ({ row, keeper: /** @type {Goalkeeping} */ (row.goalkeeping) }))
			.sort(
				(a, b) =>
					direction * (value(a.keeper) - value(b.keeper)) ||
					b.keeper.matches - a.keeper.matches ||
					a.row.name.localeCompare(b.row.name, localeTag())
			);
		const ranks = competitionRanks(keepers, (entry) => value(entry.keeper));
		return keepers.map((entry, index) => ({ ...entry, rank: ranks[index] }));
	}

	const board = $derived(ranked(SORTS.conceded).slice(0, PREVIEW_COUNT));
	const focused = $derived(focus === GOALKEEPERS_FOCUS);

	const full = $derived.by(() => {
		if (!focused) return [];
		const term = fold(query);
		return ranked(sort).filter(({ row }) => !term || fold(row.name).includes(term));
	});

	/** @param {string|null} id */
	function openFocus(id) {
		query = '';
		sortId = 'conceded';
		onFocus(id);
	}
</script>

{#snippet keeperTable(/** @type {Entry[]} */ rows)}
	<div class="scroll">
		<table class="table table-sm">
			<thead>
				<tr>
					<th class="rank">#</th>
					<th>{t('ranking.player')}</th>
					<th class="num">{t('goalkeepers.matches')}</th>
					<th class="num">{t('goalkeepers.conceded')}</th>
					<th class="num">{t('goalkeepers.cleanSheets')}</th>
					<th class="num">{t('ranking.winRate')}</th>
				</tr>
			</thead>
			<tbody>
				{#each rows as entry (entry.row.player_id)}
					<tr>
						<td class="rank" data-top={entry.rank !== null && entry.rank <= 3}>{entry.rank}</td>
						<td class="name">
							<a class="link-hover" href={playerHref(entry.row.player_id)}>{entry.row.name}</a>
						</td>
						<td class="num">{entry.keeper.matches}</td>
						<td class="num strong">{formatAverage(entry.keeper.goals_conceded_per_match)}</td>
						<td class="num">
							{entry.keeper.clean_sheets}
							<span class="muted share">({formatRate(entry.keeper.clean_sheet_rate)})</span>
						</td>
						<td class="num">{formatRate(entry.keeper.win_rate)}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
{/snippet}

{#if focused}
	<FocusView
		backLabel={t('goalkeepers.back')}
		bind:query
		onBack={() => openFocus(null)}
		title={t(sort.label)}
		hint={t('goalkeepers.hint')}
	>
		{#snippet controls()}
			<Select
				options={sortOptions}
				value={sortId}
				aria-label={t('players.sortBy')}
				onchange={(id) => id && (sortId = /** @type {SortId} */ (id))}
				class="w-full sm:max-w-xs"
			/>
		{/snippet}
		{#if full.length === 0}
			<p class="nobody">{query ? t('players.noResults', { query }) : t('leaders.empty')}</p>
		{:else}
			{@render keeperTable(full)}
		{/if}
	</FocusView>
{:else if board.length > 0}
	<section class="keepers">
		<h3 class="font-semibold">{t('goalkeepers.title')}</h3>
		<LeaderBoardCard
			title={t('goalkeepers.board')}
			hint={t('goalkeepers.hint')}
			onMore={() => openFocus(GOALKEEPERS_FOCUS)}
		>
			{@render keeperTable(board)}
		</LeaderBoardCard>
	</section>
{/if}

<style>
	.keepers {
		display: flex;
		flex-direction: column;
		gap: 10px;
	}
	.scroll {
		overflow-x: auto;
	}
	.table {
		font-size: 0.875rem;
	}
	.table th {
		font-size: 0.7rem;
		font-weight: 600;
		vertical-align: bottom;
		color: var(--ink-muted);
	}
	.rank {
		width: 2.1em;
		font-variant-numeric: tabular-nums;
		text-align: center;
		color: var(--ink-muted);
	}
	.rank[data-top='true'] {
		font-weight: 700;
		color: var(--ink-primary);
	}
	.name {
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.num {
		text-align: right;
		font-variant-numeric: tabular-nums;
	}
	td.num {
		white-space: nowrap;
	}
	.strong {
		font-weight: 700;
		color: var(--ink-primary);
	}
	.muted {
		font-size: 0.75rem;
		color: var(--ink-muted);
	}
	@media (max-width: 560px) {
		.table :where(th, td) {
			padding-inline: 4px;
		}
		.table th {
			letter-spacing: 0;
		}
		.share {
			display: block;
		}
	}
	.nobody {
		padding: 12px 8px 0;
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
</style>
