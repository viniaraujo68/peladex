<script module>
	import { formatAverage, formatRate } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';

	/** @typedef {import('$lib/types.js').Goalkeeping} Goalkeeping */
	/**
	 * @typedef {{
	 *   id: string,
	 *   label: string,
	 *   value: (keeper: Goalkeeping) => number,
	 *   format: (value: number) => string,
	 *   detail: (keeper: Goalkeeping) => string,
	 *   lowerWins?: boolean
	 * }} Board
	 */

	/** @param {Goalkeeping} keeper */
	const matchesIn = (keeper) => t('common.matches', { count: keeper.matches });

	/** @type {Board[]} */
	const BOARDS = [
		{
			id: 'goalkeepers_conceded',
			label: 'goalkeepers.sortConceded',
			value: (keeper) => keeper.goals_conceded_per_match,
			format: formatAverage,
			detail: (keeper) =>
				t('metric.detail.goals_conceded', { count: keeper.goals_conceded, matches: matchesIn(keeper) }),
			lowerWins: true
		},
		{
			id: 'goalkeepers_clean_sheets',
			label: 'goalkeepers.sortCleanSheets',
			value: (keeper) => keeper.clean_sheet_rate,
			format: formatRate,
			detail: (keeper) =>
				t('goalkeepers.detailCleanSheets', { count: keeper.clean_sheets, matches: matchesIn(keeper) })
		},
		{
			id: 'goalkeepers_win_rate',
			label: 'goalkeepers.sortWinRate',
			value: (keeper) => keeper.win_rate,
			format: formatRate,
			detail: (keeper) =>
				t('metric.detailRate', { wins: keeper.wins, draws: keeper.draws, losses: keeper.losses })
		},
		{
			id: 'goalkeepers_matches_per_matchday',
			label: 'goalkeepers.sortMatchesPerMatchday',
			value: (keeper) => keeper.matches / keeper.matchdays,
			format: formatAverage,
			detail: (keeper) =>
				t('metric.detailMatches', {
					count: keeper.matches,
					days: t('common.days', { count: keeper.matchdays })
				})
		},
		{
			id: 'goalkeepers_matches',
			label: 'goalkeepers.sortMatches',
			value: (keeper) => keeper.matches,
			format: String,
			detail: (keeper) => t('metric.detailDays', { count: keeper.matchdays })
		}
	];

	/** @type {Record<string, string>} */
	const MATCHES_VARIANT_LABELS = {
		goalkeepers_matches_per_matchday: 'metric.variant.matches_per_matchday',
		goalkeepers_matches: 'metric.variant.matches'
	};
	const MATCHES_VARIANTS = Object.keys(MATCHES_VARIANT_LABELS);

	export const GOALKEEPER_IDS = BOARDS.map((board) => board.id);
</script>

<script>
	import { SegmentedControl, Select } from '@viniaraujo68/plinth/components';
	import { competitionRanks } from '@viniaraujo68/plinth/table';
	import { fold } from '$lib/fold.js';
	import { localeTag } from '$lib/i18n.svelte.js';
	import { revealListRows } from '$lib/scroll.js';
	import BoardDeck from './BoardDeck.svelte';
	import ColumnList from './ColumnList.svelte';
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

	const PREVIEW_COUNT = 5;

	let query = $state('');
	let matchesVariant = $state(MATCHES_VARIANTS[0]);
	let focusView = $state(/** @type {HTMLElement|undefined} */ (undefined));

	const keepers = $derived(
		ranking
			.filter((row) => row.goalkeeping)
			.map((row) => ({ row, keeper: /** @type {Goalkeeping} */ (row.goalkeeping) }))
	);

	/** @param {Board} board */
	function ranked({ value, lowerWins }) {
		const direction = lowerWins ? 1 : -1;
		const sorted = [...keepers].sort(
			(a, b) =>
				direction * (value(a.keeper) - value(b.keeper)) ||
				b.keeper.matches - a.keeper.matches ||
				a.row.name.localeCompare(b.row.name, localeTag())
		);
		const ranks = competitionRanks(sorted, (entry) => value(entry.keeper));
		return sorted.map((entry, index) => ({ ...entry, rank: ranks[index] }));
	}

	const focused = $derived(BOARDS.find((board) => board.id === focus) ?? null);
	const shownMatchesVariant = $derived(
		focused && MATCHES_VARIANTS.includes(focused.id) ? focused.id : matchesVariant
	);
	const shownBoards = $derived(
		BOARDS.filter((board) => !MATCHES_VARIANTS.includes(board.id) || board.id === shownMatchesVariant)
	);
	const variantChoices = $derived(
		MATCHES_VARIANTS.map((id) => ({ id, label: t(MATCHES_VARIANT_LABELS[id]) }))
	);

	const boards = $derived(
		shownBoards.map((board) => {
			const scoring = ranked(board).filter(
				({ keeper }) => board.lowerWins || board.value(keeper) > 0
			);
			const shown = scoring.slice(0, PREVIEW_COUNT);
			const last = shown.at(-1);
			const tiedOut = last
				? scoring.slice(PREVIEW_COUNT).filter((entry) => entry.rank === last.rank).length
				: 0;
			return { board, shown, tiedOut };
		})
	);

	const boardOptions = $derived(
		shownBoards.map((board) => ({
			value: board.id,
			label: t(MATCHES_VARIANTS.includes(board.id) ? 'goalkeepers.matches' : board.label)
		}))
	);

	const full = $derived.by(() => {
		if (!focused) return [];
		const term = fold(query);
		return ranked(focused).filter(({ row }) => !term || fold(row.name).includes(term));
	});

	/** @param {string|null} id */
	async function openFocus(id) {
		query = '';
		if (id && MATCHES_VARIANTS.includes(id)) matchesVariant = id;
		const opening = id !== null && !focused;
		await onFocus(id);
		if (opening && focusView) revealListRows(focusView);
	}
</script>

{#if focused}
	<FocusView
		backLabel={t('goalkeepers.back')}
		bind:query
		onBack={() => openFocus(null)}
		title={t(focused.label)}
		rows={keepers.length}
		bind:element={focusView}
	>
		{#snippet controls()}
			<Select
				options={boardOptions}
				value={focused.id}
				aria-label={t('players.sortBy')}
				onchange={(id) => id && openFocus(id)}
				class="w-full sm:max-w-xs"
			/>
			{#if MATCHES_VARIANTS.includes(focused.id)}
				<SegmentedControl
					options={variantChoices}
					value={focused.id}
					label={t('goalkeepers.matches')}
					onchange={(id) => openFocus(id)}
				/>
			{/if}
		{/snippet}
		{#if full.length === 0}
			<p class="nobody">{query ? t('players.noResults', { query }) : t('leaders.empty')}</p>
		{:else}
			<ColumnList count={full.length}>
				{#each full as entry (entry.row.player_id)}
					<li class="krow">
						<span class="rank" data-top={entry.rank !== null && entry.rank <= 3}>{entry.rank}</span>
						<a class="kname link-hover" href={playerHref(entry.row.player_id)}>{entry.row.name}</a>
						<span class="kdetail">{focused.detail(entry.keeper)}</span>
						<span class="kvalue">{focused.format(focused.value(entry.keeper))}</span>
					</li>
				{/each}
			</ColumnList>
		{/if}
	</FocusView>
{:else if keepers.length > 0}
	<BoardDeck count={boards.length} label={t('goalkeepers.title')}>
		{#snippet head()}<h3 class="font-semibold">{t('goalkeepers.title')}</h3>{/snippet}
		{#each boards as { board, shown, tiedOut } (board.id)}
			<LeaderBoardCard
				title={t(board.label)}
				empty={shown.length === 0 ? t('leaders.empty') : null}
				onMore={() => openFocus(board.id)}
			>
				{#snippet controls()}
					{#if MATCHES_VARIANTS.includes(board.id)}
						<SegmentedControl
							size="sm"
							class="touch"
							options={variantChoices}
							value={matchesVariant}
							label={t('goalkeepers.matches')}
							onchange={(id) => (matchesVariant = id)}
						/>
					{/if}
				{/snippet}
				<ol class="list">
					{#each shown as entry (entry.row.player_id)}
						<li class="krow compact">
							<span class="rank" data-top={entry.rank !== null && entry.rank <= 3}>
								{entry.rank}
							</span>
							<a class="kname link-hover" href={playerHref(entry.row.player_id)}>
								{entry.row.name}
							</a>
							<span class="kvalue">{board.format(board.value(entry.keeper))}</span>
						</li>
					{/each}
				</ol>
				{#if tiedOut > 0}
					<p class="tied">{t('leaders.tiedOut', { count: tiedOut })}</p>
				{/if}
			</LeaderBoardCard>
		{/each}
	</BoardDeck>
{/if}

<style>
	.list {
		display: flex;
		flex-direction: column;
	}
	.krow {
		display: grid;
		grid-template-columns: 2.1em minmax(0, 1fr) auto auto;
		align-items: center;
		gap: 10px;
		padding: 7px 8px;
		border-bottom: 1px solid color-mix(in oklch, var(--color-base-content) 7%, transparent);
	}
	.krow:last-child {
		border-bottom: 0;
	}
	.krow.compact {
		grid-template-columns: 1.8em minmax(0, 1fr) auto;
		padding: 5px 0;
	}
	.rank {
		font-size: 0.85rem;
		font-variant-numeric: tabular-nums;
		text-align: center;
		color: var(--ink-muted);
	}
	.rank[data-top='true'] {
		font-weight: 700;
		color: var(--ink-primary);
	}
	.kname {
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.kdetail {
		font-size: 0.72rem;
		color: var(--ink-muted);
		text-align: right;
	}
	.kvalue {
		min-width: 3.4em;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		text-align: right;
		color: var(--ink-primary);
	}
	.tied,
	.nobody {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.nobody {
		padding: 12px 8px 0;
	}
	@media (max-width: 560px) {
		.krow:not(.compact) {
			grid-template-columns: 2.1em minmax(0, 1fr) auto;
		}
		.kdetail {
			grid-column: 2 / 4;
			grid-row: 2;
			text-align: left;
		}
	}
</style>
