<script>
	import { fold } from '$lib/fold.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { competitionRanks } from '@viniaraujo68/plinth/table';
	import { revealListRows } from '$lib/scroll.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import BoardDeck from './BoardDeck.svelte';
	import FocusBar from './FocusBar.svelte';

	/**
	 * @type {{
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   minMatchdays: number,
	 *   playerHref: (playerId: number) => string,
	 *   focus: string|null,
	 *   onFocus: (id: string|null) => void
	 * }}
	 */
	let { ranking, minMatchdays, playerHref, focus, onFocus } = $props();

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
		return { rows: all.slice(0, PREVIEW_COUNT), all: () => all };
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
							id: 'scoring',
							title: t('streaks.scoring'),
							hint: t('streaks.scoringHint'),
							phrase: 'streaks.inARow',
							...streak((r) => r.goal_streak)
						},
						{
							id: 'drought',
							title: t('streaks.drought'),
							hint: t('streaks.droughtHint'),
							phrase: 'streaks.withoutScoring',
							...streak(
								(r) => r.goal_drought,
								(r) => r.goals > 0
							)
						}
					]
				: []),
			{
				id: 'titles',
				title: t('streaks.titles'),
				phrase: 'streaks.inARow',
				...streak((r) => r.title_streak)
			},
			{
				id: 'presence',
				title: t('streaks.presence'),
				phrase: 'streaks.inARow',
				...streak((r) => r.presence_streak)
			},
			{
				id: 'missing',
				title: t('streaks.missing'),
				hint: t('streaks.missingHint', { count: minMatchdays }),
				phrase: 'streaks.away',
				...streak(
					(r) => r.absent_matchdays,
					(r) => r.matchdays >= minMatchdays
				)
			}
		])
	);

	const hasAny = $derived(boards.some((board) => board.rows.length > 0));

	const focused = $derived(
		boards.find((board) => `streak-${board.id}` === focus) ?? null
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
	<section class="flex flex-col gap-3" bind:this={focusView}>
		<FocusBar backLabel={t('streaks.back')} bind:query onBack={() => openFocus(null)} />
		<div class="card streak bg-base-100 p-4">
			<span class="stitle">{focused.title}</span>
			{#if focused.hint}<span class="hint">{focused.hint}</span>{/if}
			{#if full.length === 0}
				<p class="hint mt-3">{query ? t('players.noResults', { query }) : t('streaks.nobody')}</p>
			{:else}
				<ol class="list spread mt-2">
					{#each full as entry (entry.row.player_id)}
						<li class="srow">
							<span class="srank">{entry.rank}</span>
							<a class="sname link-hover" href={playerHref(entry.row.player_id)}>
								{entry.row.name}
							</a>
							<span class="svalue">{t(focused.phrase, { count: entry.count })}</span>
						</li>
					{/each}
				</ol>
			{/if}
		</div>
	</section>
{:else if hasAny}
	<BoardDeck count={boards.length} label={t('streaks.title')}>
		{#snippet head()}<h3 class="font-semibold">{t('streaks.title')}</h3>{/snippet}
		{#each boards as board (board.id)}
			<div class="card streak bg-base-100 p-4">
				<span class="stitle">{board.title}</span>
				{#if board.hint}<span class="hint">{board.hint}</span>{/if}
				{#if board.rows.length === 0}
					<p class="hint">{t('streaks.nobody')}</p>
				{:else}
					<ol class="list">
						{#each board.rows as entry (entry.row.player_id)}
							<li class="srow">
								<a class="sname link-hover" href={playerHref(entry.row.player_id)}>
									{entry.row.name}
								</a>
								<span class="svalue">{t(board.phrase, { count: entry.count })}</span>
							</li>
						{/each}
					</ol>
				{/if}
				<button
					type="button"
					class="btn btn-sm btn-ghost more"
					onclick={() => openFocus(`streak-${board.id}`)}
				>
					{t('leaders.seeAll')}
				</button>
			</div>
		{/each}
	</BoardDeck>
{/if}

<style>
	.streak {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.stitle {
		font-size: 0.72rem;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.hint {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.list {
		display: flex;
		flex-direction: column;
	}
	.list.spread {
		display: block;
		column-width: 30rem;
		column-gap: 32px;
	}
	.spread > .srow {
		break-inside: avoid;
	}
	.more {
		align-self: flex-start;
		margin-top: auto;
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
