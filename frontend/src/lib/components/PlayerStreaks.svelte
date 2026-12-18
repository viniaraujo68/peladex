<script module>
	export const STREAK_IDS = [
		'goal_streak',
		'goal_drought',
		'title_streak',
		'presence_streak',
		'absent_matchdays'
	];
</script>

<script>
	import { fold } from '$lib/fold.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { competitionRanks } from '@viniaraujo68/plinth/table';
	import { revealListRows } from '$lib/scroll.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import BoardDeck from './BoardDeck.svelte';
	import ColumnList from './ColumnList.svelte';
	import FocusView from './FocusView.svelte';
	import LeaderBoardCard from './LeaderBoardCard.svelte';

	/**
	 * @type {{
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   minQualifyingMatchdays: number,
	 *   playerHref: (playerId: number) => string,
	 *   focus: string|null,
	 *   onFocus: (id: string|null) => void
	 * }}
	 */
	let { ranking, minQualifyingMatchdays, playerHref, focus, onFocus } = $props();

	/** @typedef {import('$lib/types.js').PlayerRow} Row */

	const tracking = getTracking();

	const PREVIEW_COUNT = 5;

	let query = $state('');
	let focusView = $state(/** @type {HTMLElement|undefined} */ (undefined));

	/**
	 * @param {(row: Row) => number} value
	 * @param {(row: Row) => boolean} eligible
	 */
	function ordered(value, eligible) {
		const rows = ranking
			.filter((row) => eligible(row) && value(row) > 0)
			.sort(
				(a, b) =>
					value(b) - value(a) || b.matches - a.matches || a.name.localeCompare(b.name, localeTag())
			);
		const ranks = competitionRanks(rows, value);
		return rows.map((row, index) => ({ row, count: value(row), rank: ranks[index] }));
	}

	/**
	 * @param {(row: Row) => number} value
	 * @param {(row: Row) => boolean} [eligible]
	 */
	function streak(value, eligible = () => true) {
		const all = ordered(value, eligible);
		const rows = all.slice(0, PREVIEW_COUNT);
		const last = rows.at(-1);
		const tiedOut = last ? all.slice(PREVIEW_COUNT).filter((e) => e.rank === last.rank).length : 0;
		return { rows, tiedOut, all: () => all };
	}

	/**
	 * @typedef {ReturnType<typeof streak> & {
	 *   id: string, title: string, hint?: string, phrase: string
	 * }} Board
	 */

	const boards = $derived(
		/** @type {Board[]} */ ([
			...(tracking.trackScorers
				? [
						{
							id: 'goal_streak',
							title: t('streaks.scoring'),
							hint: t('streaks.scoringHint'),
							phrase: 'streaks.inARow',
							...streak((r) => r.goal_streak ?? 0)
						},
						{
							id: 'goal_drought',
							title: t('streaks.drought'),
							hint: t('streaks.droughtHint'),
							phrase: 'streaks.withoutScoring',
							...streak(
								(r) => r.goal_drought ?? 0,
								(r) => (r.goals ?? 0) > 0
							)
						}
					]
				: []),
			{
				id: 'title_streak',
				title: t('streaks.titles'),
				phrase: 'streaks.inARow',
				...streak((r) => r.title_streak)
			},
			{
				id: 'presence_streak',
				title: t('streaks.presence'),
				phrase: 'streaks.inARow',
				...streak((r) => r.presence_streak)
			},
			{
				id: 'absent_matchdays',
				title: t('streaks.missing'),
				hint: t('streaks.missingHint', { count: minQualifyingMatchdays }),
				phrase: 'streaks.away',
				...streak(
					(r) => r.absent_matchdays,
					(r) => r.matchdays >= minQualifyingMatchdays
				)
			}
		])
	);

	const hasAny = $derived(boards.some((board) => board.rows.length > 0));

	const focused = $derived(
		boards.find((board) => board.id === focus) ?? null
	);

	const full = $derived.by(() => {
		if (!focused) return [];
		const term = fold(query);
		return focused.all().filter(({ row }) => !term || fold(row.name).includes(term));
	});

	/** @param {string|null} id */
	async function openFocus(id) {
		query = '';
		const opening = id !== null && !focused;
		await onFocus(id);
		if (opening && focusView) revealListRows(focusView);
	}
</script>

{#if focused}
	<FocusView
		backLabel={t('streaks.back')}
		bind:query
		onBack={() => openFocus(null)}
		title={focused.title}
		hint={focused.hint}
		rows={focused.all().length}
		bind:element={focusView}
	>
		{#if full.length === 0}
			<p class="nobody">{query ? t('players.noResults', { query }) : t('streaks.nobody')}</p>
		{:else}
			<ColumnList count={full.length} class="mt-2">
				{#each full as entry (entry.row.player_id)}
					<li class="srow inset">
						<span class="srank">{entry.rank}</span>
						<a class="sname link-hover" href={playerHref(entry.row.player_id)}>
							{entry.row.name}
						</a>
						<span class="svalue">{t(focused.phrase, { count: entry.count })}</span>
					</li>
				{/each}
			</ColumnList>
		{/if}
	</FocusView>
{:else if hasAny}
	<BoardDeck count={boards.length} label={t('streaks.title')}>
		{#snippet head()}<h3 class="font-semibold">{t('streaks.title')}</h3>{/snippet}
		{#each boards as board (board.id)}
			<LeaderBoardCard
				title={board.title}
				hint={board.hint}
				empty={board.rows.length === 0 ? t('streaks.nobody') : null}
				onMore={() => openFocus(board.id)}
			>
				<ol class="list">
					{#each board.rows as entry (entry.row.player_id)}
						<li class="srow">
							<span class="srank">{entry.rank}</span>
							<a class="sname link-hover" href={playerHref(entry.row.player_id)}>
								{entry.row.name}
							</a>
							<span class="svalue">{t(board.phrase, { count: entry.count })}</span>
						</li>
					{/each}
				</ol>
				{#if board.tiedOut > 0}
					<p class="tied">{t('leaders.tiedOut', { count: board.tiedOut })}</p>
				{/if}
			</LeaderBoardCard>
		{/each}
	</BoardDeck>
{/if}

<style>
	.nobody {
		padding: 12px 8px 0;
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.list {
		display: flex;
		flex-direction: column;
	}
	.tied {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.srank {
		min-width: 1.8em;
		font-size: 0.85rem;
		font-variant-numeric: tabular-nums;
		color: var(--ink-muted);
	}
	.srow {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 8px;
		padding: 5px 0;
		border-bottom: 1px solid color-mix(in oklch, var(--color-base-content) 7%, transparent);
	}
	.srow.inset {
		padding-inline: 8px;
	}
	.srow:last-child {
		border-bottom: 0;
	}
	.sname {
		flex: 1;
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.svalue {
		flex: none;
		font-size: 0.8rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
		color: var(--ink-primary);
	}
</style>
