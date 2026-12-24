<script>
	import { SegmentedControl, Select } from '@viniaraujo68/plinth/components';
	import { boardPreview, rankBoard } from '$lib/boards.js';
	import { fold } from '$lib/fold.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { revealListRows } from '$lib/scroll.js';
	import BoardDeck from './BoardDeck.svelte';
	import ColumnList from './ColumnList.svelte';
	import FocusView from './FocusView.svelte';
	import LeaderBoardCard from './LeaderBoardCard.svelte';
	import RankMove from './RankMove.svelte';

	/** @typedef {import('$lib/boards.js').Board} Board */
	/** @typedef {import('$lib/types.js').PlayerRow} Row */

	/**
	 * @type {{
	 *   label: string,
	 *   backLabel: string,
	 *   controls?: import('svelte').Snippet,
	 *   filters?: import('svelte').Snippet,
	 *   boards: Board[],
	 *   previousBoards: Board[],
	 *   ranking: Row[],
	 *   previousRanking: Row[],
	 *   playerHref: (playerId: number) => string,
	 *   focus: string|null,
	 *   onFocus: (id: string|null) => void|Promise<void>
	 * }}
	 */
	let {
		label,
		backLabel,
		controls: sectionControls,
		filters,
		boards,
		previousBoards,
		ranking,
		previousRanking,
		playerHref,
		focus,
		onFocus
	} = $props();

	const PREVIEW_COUNT = 5;

	let query = $state('');
	let focusView = $state(/** @type {HTMLElement|undefined} */ (undefined));
	let chosen = $state(/** @type {Record<string, string>} */ ({}));

	const focused = $derived(boards.find((board) => board.id === focus) ?? null);

	/** @param {Board} board */
	const variantsOf = (board) =>
		boards.filter((other) => other.variant && other.variant.group === board.variant?.group);

	/** @param {Board} board */
	function shownVariant(board) {
		const group = board.variant?.group;
		if (!group) return board.id;
		if (focused?.variant?.group === group) return focused.id;
		return chosen[group] ?? variantsOf(board)[0].id;
	}

	const shownBoards = $derived(boards.filter((board) => shownVariant(board) === board.id));
	const boardOptions = $derived(
		shownBoards.map((board) => ({ value: board.id, label: board.label }))
	);

	/** @param {Board} board @returns {Map<number, number|null>|null} */
	function previousRanks(board) {
		const before = board.moves ? previousBoards.find((other) => other.id === board.id) : null;
		if (!before || previousRanking.length === 0) return null;
		const { ranked } = rankBoard(before, previousRanking, localeTag());
		return new Map(ranked.map((entry) => [entry.row.player_id, entry.rank]));
	}

	const decks = $derived(
		shownBoards.map((board) => {
			const { ranked } = rankBoard(board, ranking, localeTag());
			return {
				board,
				before: previousRanks(board),
				...boardPreview(board, ranked, PREVIEW_COUNT)
			};
		})
	);

	const others = $derived(decks.filter((deck) => deck.board.id !== focused?.id));

	const full = $derived.by(() => {
		if (!focused) return null;
		const { ranked, unranked } = rankBoard(focused, ranking, localeTag());
		const term = fold(query);
		const matches = (/** @type {Row} */ row) => !term || fold(row.name).includes(term);
		return {
			rows: Math.max(ranked.length, unranked.length),
			before: previousRanks(focused),
			ranked: ranked.filter(({ row }) => matches(row)),
			unranked: unranked.filter(matches)
		};
	});

	/** @param {string|null} id */
	async function openFocus(id) {
		query = '';
		const board = boards.find((other) => other.id === id);
		if (board?.variant) chosen[board.variant.group] = board.id;
		const opening = id !== null && !focused;
		await onFocus(id);
		if (opening && focusView) revealListRows(focusView);
	}

	/** @param {Board} board @param {string} id */
	function chooseVariant(board, id) {
		if (board.variant) chosen[board.variant.group] = id;
	}
</script>

{#snippet variantBar(/** @type {Board} */ board, /** @type {(id: string) => void} */ onchange, /** @type {boolean} */ compact)}
	{#if board.variant}
		<SegmentedControl
			size={compact ? 'sm' : undefined}
			class={compact ? 'touch' : undefined}
			options={variantsOf(board).map((other) => ({
				id: other.id,
				label: other.variant?.label ?? other.label
			}))}
			value={board.id}
			label={board.label}
			{onchange}
		/>
	{/if}
{/snippet}

{#snippet entryRow(
	/** @type {Board} */ board,
	/** @type {Row} */ row,
	/** @type {number|null} */ rank,
	/** @type {Map<number, number|null>|null} */ before,
	/** @type {boolean} */ compact
)}
	<li class="brow" class:compact class:muted={rank === null}>
		<span class="rank" data-top={rank !== null && rank <= 3}>{rank ?? '—'}</span>
		<span class="bname">
			<a class="link-hover" href={playerHref(row.player_id)}>{row.name}</a>
			{#if before && rank !== null}
				<RankMove {rank} previous={before.get(row.player_id) ?? null} />
			{/if}
		</span>
		{#if !compact && board.detail}<span class="bdetail">{board.detail(row)}</span>{/if}
		<span class="bvalue" class:phrase={board.phrase}>{board.display(row)}</span>
	</li>
{/snippet}

{#snippet deckCard(/** @type {(typeof decks)[number]} */ { board, before, shown, tiedOut })}
	<LeaderBoardCard
		title={board.title}
		hint={board.hint}
		empty={shown.length === 0 ? board.empty : null}
		onMore={() => openFocus(board.id)}
	>
		{#snippet controls()}
			{@render variantBar(board, (id) => chooseVariant(board, id), true)}
		{/snippet}
		<ol class="list">
			{#each shown as entry (entry.row.player_id)}
				{@render entryRow(board, entry.row, entry.rank, before, true)}
			{/each}
		</ol>
		{#if tiedOut > 0}
			<p class="tied">{t('leaders.tiedOut', { count: tiedOut })}</p>
		{/if}
	</LeaderBoardCard>
{/snippet}

{#if focused && full}
	<FocusView
		{backLabel}
		bind:query
		onBack={() => openFocus(null)}
		title={focused.title}
		hint={focused.hint}
		rows={full.rows}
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
			{@render variantBar(focused, openFocus, false)}
			{@render sectionControls?.()}
			{@render filters?.()}
		{/snippet}
		{#snippet aside()}
			<div class="others">
				{#each others as deck (deck.board.id)}
					{@render deckCard(deck)}
				{/each}
			</div>
		{/snippet}
		{#if full.ranked.length === 0 && full.unranked.length === 0}
			<p class="nobody">{query ? t('players.noResults', { query }) : focused.empty}</p>
		{/if}
		<ColumnList count={full.ranked.length}>
			{#each full.ranked as entry (entry.row.player_id)}
				{@render entryRow(focused, entry.row, entry.rank, full.before, false)}
			{/each}
		</ColumnList>
		{#if full.unranked.length}
			<p class="divider-label">{focused.unrankedLabel}</p>
			<ColumnList count={full.unranked.length}>
				{#each full.unranked as row (row.player_id)}
					{@render entryRow(focused, row, null, null, false)}
				{/each}
			</ColumnList>
		{/if}
	</FocusView>
{:else}
	<BoardDeck count={decks.length} {label} head={sectionControls}>
		{#each decks as deck (deck.board.id)}
			{@render deckCard(deck)}
		{/each}
	</BoardDeck>
{/if}

<style>
	.list {
		display: flex;
		flex-direction: column;
	}
	.others {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
		gap: 12px;
	}
	.brow {
		display: grid;
		grid-template-columns: 2.1em minmax(0, 1fr) auto auto;
		align-items: center;
		gap: 10px;
		padding: 7px 8px;
		border-bottom: 1px solid color-mix(in oklch, var(--color-base-content) 7%, transparent);
	}
	.brow:last-child {
		border-bottom: 0;
	}
	.brow {
		position: relative;
	}
	.bname a::after {
		content: '';
		position: absolute;
		inset: 0;
	}
	.brow.compact {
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
	.bname {
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.bdetail {
		font-size: 0.72rem;
		color: var(--ink-muted);
		text-align: right;
	}
	.bvalue {
		min-width: 3.4em;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		text-align: right;
		color: var(--ink-primary);
	}
	.bvalue.phrase {
		min-width: 0;
		font-size: 0.8rem;
		font-weight: 600;
	}
	.muted .bname,
	.muted .bvalue {
		color: var(--ink-muted);
		font-weight: 500;
	}
	.divider-label {
		margin: 10px 8px 2px;
		padding-top: 10px;
		border-top: 1px dashed color-mix(in oklch, var(--color-base-content) 18%, transparent);
		font-size: 0.72rem;
		color: var(--ink-muted);
	}
	.tied,
	.nobody {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.nobody {
		padding: 12px 8px 0;
	}
	@media (min-width: 1000px) {
		.brow.compact {
			grid-template-columns: 1.5em minmax(0, 1fr) auto;
			gap: 6px;
		}
		.compact .bvalue {
			min-width: 0;
		}
	}
	@media (max-width: 560px) {
		.brow:not(.compact) {
			grid-template-columns: 2.1em minmax(0, 1fr) auto;
		}
		.bdetail {
			grid-column: 2 / 4;
			grid-row: 2;
			text-align: left;
		}
	}
</style>
