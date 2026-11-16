<script>
	import { SINGLE_GAME_UNITS, getDayTypeView, visibleUnit } from '$lib/dayType.js';
	import { SegmentedControl, Select } from '@viniaraujo68/plinth/components';
	import { fold } from '$lib/fold.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import {
		VARIANT_GROUPS,
		availableMetrics,
		formatMetric,
		metricDetail,
		metricTitle,
		metricValue,
		rankRows,
		unitOptions,
		unitCaption,
		variantGroup,
		variantOptions
	} from '$lib/metrics.js';
	import { revealListRows } from '$lib/scroll.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import BoardDeck from './BoardDeck.svelte';
	import FocusBar from './FocusBar.svelte';
	import RankMove from './RankMove.svelte';

	/**
	 * @type {{
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   previousRanking: import('$lib/types.js').PlayerRow[],
	 *   minMatchdays: number,
	 *   playerHref: (playerId: number) => string,
	 *   focus: import('$lib/metrics.js').MetricId|null,
	 *   unit: import('$lib/metrics.js').Unit,
	 *   onFocus: (id: import('$lib/metrics.js').MetricId|null) => void,
	 *   onUnit: (unit: import('$lib/metrics.js').Unit) => void
	 * }}
	 */
	let { ranking, previousRanking, minMatchdays, playerHref, focus, unit: requestedUnit, onFocus, onUnit } =
		$props();

	/** @typedef {import('$lib/metrics.js').MetricId} MetricId */
	/** @typedef {import('$lib/metrics.js').Metric} Metric */

	const tracking = getTracking();

	const PREVIEW_COUNT = 5;

	let query = $state('');
	let focusView = $state(/** @type {HTMLElement|undefined} */ (undefined));

	let variants = $state(
		/** @type {Record<string, MetricId>} */ (
			Object.fromEntries(VARIANT_GROUPS.map((group) => [group.id, group.variants[0]]))
		)
	);

	const metrics = $derived(availableMetrics(tracking));
	const focused = $derived(metrics.find((m) => m.id === focus) ?? null);
	const hasUnitMetric = $derived(metrics.some((m) => m.perUnit && !m.fixedUnit));
	const hasPrevious = $derived(previousRanking.length > 0);

	/** @param {MetricId} id */
	function shownVariant(id) {
		const group = variantGroup(id);
		if (!group) return id;
		return focused && group.variants.includes(focused.id) ? focused.id : variants[group.id];
	}

	const boardMetrics = $derived(
		metrics.filter((m) => !variantGroup(m.id) || m.id === variants[variantGroup(m.id)?.id ?? ''])
	);

	const dayView = getDayTypeView();
	const unit = $derived(visibleUnit(requestedUnit, dayView.single));
	const unitChoices = $derived(unitOptions(dayView.single ? SINGLE_GAME_UNITS : undefined));
	const metricOptions = $derived(
		metrics
			.filter((m) => m.id === shownVariant(m.id))
			.map((m) => ({ value: m.id, label: t(`metric.${variantGroup(m.id)?.id ?? m.id}`) }))
	);

	/** @param {Metric} metric */
	function previousRanks(metric) {
		if (!hasPrevious) return new Map();
		const { ranked, ranks } = rankRows(previousRanking, metric, unit, localeTag());
		return new Map(ranked.map((row, index) => [row.player_id, ranks[index]]));
	}

	const boards = $derived(
		boardMetrics.map((metric) => {
			const { ranked, ranks } = rankRows(ranking, metric, unit, localeTag());
			const before = previousRanks(metric);
			const scoring = ranked
				.map((row, index) => ({
					row,
					rank: ranks[index],
					previous: before.get(row.player_id) ?? null
				}))
				.filter(({ row }) => metric.lowerWins || (metricValue(row, metric, unit) ?? 0) > 0);
			const shown = scoring.slice(0, PREVIEW_COUNT);
			const last = shown.at(-1);
			const tiedOut = last ? scoring.slice(PREVIEW_COUNT).filter((e) => e.rank === last.rank).length : 0;
			return { metric, group: variantGroup(metric.id), shown, tiedOut };
		})
	);

	const full = $derived.by(() => {
		if (!focused) return null;
		const { ranked, ranks, unranked } = rankRows(ranking, focused, unit, localeTag());
		const before = previousRanks(focused);
		const term = fold(query);
		const matches = (/** @type {import('$lib/types.js').PlayerRow} */ row) =>
			!term || fold(row.name).includes(term);
		return {
			ranked: ranked
				.map((row, index) => ({
					row,
					rank: ranks[index],
					previous: before.get(row.player_id) ?? null
				}))
				.filter(({ row }) => matches(row)),
			unranked: unranked.filter(matches)
		};
	});

	/** @param {MetricId|null} id */
	async function openFocus(id) {
		query = '';
		const group = id ? variantGroup(id) : null;
		if (id && group) variants[group.id] = id;
		const opening = id !== null && !focused;
		await onFocus(id);
		if (opening && focusView) revealListRows(focusView);
	}
</script>

{#snippet unitBar()}
	<SegmentedControl
		options={unitChoices}
		value={unit}
		label={t('unit.label')}
		caption={unitCaption(tracking)}
		onchange={(id) => onUnit(/** @type {import('$lib/metrics.js').Unit} */ (id))}
	/>
{/snippet}

{#snippet variantBar(/** @type {MetricId} */ current)}
	{@const group = variantGroup(current)}
	{#if group}
		<SegmentedControl
			options={variantOptions(group)}
			value={current}
			label={t(`metric.${group.id}`)}
			onchange={(id) => openFocus(/** @type {MetricId} */ (id))}
		/>
	{/if}
{/snippet}

{#if ranking.length === 0}
	<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">
		{t('ranking.empty')}
	</div>
{:else if focused && full}
	<div class="wrap" bind:this={focusView}>
		<FocusBar backLabel={t('leaders.back')} bind:query onBack={() => openFocus(null)} />
		<Select
			options={metricOptions}
			value={focused.id}
			aria-label={t('players.sortBy')}
			onchange={(id) => id && openFocus(/** @type {MetricId} */ (id))}
			class="w-full sm:max-w-xs"
		/>
		{#if focused.perUnit && !focused.fixedUnit}{@render unitBar()}{/if}
		{@render variantBar(focused.id)}

		<section class="card bg-base-100 p-2 sm:p-4">
			<h3 class="ltitle px-2 pt-1">{metricTitle(focused, unit)}</h3>
			{#if full.ranked.length === 0 && full.unranked.length === 0}
				<p class="px-2 py-8 text-center text-base-content/65">
					{t('players.noResults', { query })}
				</p>
			{/if}
			<ol class="list spread">
				{#each full.ranked as entry (entry.row.player_id)}
					<li class="lrow">
						<span class="rank" data-top={entry.rank !== null && entry.rank <= 3}>
							{entry.rank}
						</span>
						<span class="lname">
							<a class="link-hover" href={playerHref(entry.row.player_id)}>{entry.row.name}</a>
							{#if hasPrevious}<RankMove rank={entry.rank} previous={entry.previous} />{/if}
						</span>
						<span class="ldetail">{metricDetail(entry.row, focused)}</span>
						<span class="lvalue">
							{formatMetric(metricValue(entry.row, focused, unit), focused, unit)}
						</span>
					</li>
				{/each}
			</ol>
			{#if full.unranked.length}
				<p class="divider-label">{t('leaders.fewDays', { count: minMatchdays })}</p>
				<ol class="list spread muted">
					{#each full.unranked as row (row.player_id)}
						<li class="lrow">
							<span class="rank">—</span>
							<a class="lname link-hover" href={playerHref(row.player_id)}>{row.name}</a>
							<span class="ldetail">{metricDetail(row, focused)}</span>
							<span class="lvalue">
								{formatMetric(metricValue(row, focused, unit), focused, unit)}
							</span>
						</li>
					{/each}
				</ol>
			{/if}
		</section>
	</div>
{:else}
	<BoardDeck count={boards.length} label={t('leaders.title')} head={hasUnitMetric ? unitBar : undefined}>
		{#each boards as board (board.metric.id)}
			<section class="card leader bg-base-100 p-4">
				<div class="lhead">
					<h3 class="ltitle">{metricTitle(board.metric, unit)}</h3>
					{#if board.group}
						{@const group = board.group}
						<SegmentedControl
							size="sm"
							options={variantOptions(group)}
							value={variants[group.id]}
							label={t(`metric.${group.id}`)}
							onchange={(id) => (variants[group.id] = /** @type {MetricId} */ (id))}
						/>
					{/if}
				</div>
				{#if board.shown.length === 0}
					<p class="lempty">{t('leaders.empty')}</p>
				{:else}
					<ol class="list">
						{#each board.shown as entry (entry.row.player_id)}
							<li class="lrow compact">
								<span class="rank" data-top={entry.rank !== null && entry.rank <= 3}>
									{entry.rank}
								</span>
								<span class="lname">
									<a class="link-hover" href={playerHref(entry.row.player_id)}>{entry.row.name}</a>
									{#if hasPrevious}<RankMove rank={entry.rank} previous={entry.previous} />{/if}
								</span>
								<span class="lvalue">
									{formatMetric(metricValue(entry.row, board.metric, unit), board.metric, unit)}
								</span>
							</li>
						{/each}
					</ol>
					{#if board.tiedOut > 0}
						<p class="tied">{t('leaders.tiedOut', { count: board.tiedOut })}</p>
					{/if}
				{/if}
				<button type="button" class="btn btn-sm btn-ghost more" onclick={() => openFocus(board.metric.id)}>
					{t('leaders.seeAll')}
				</button>
			</section>
		{/each}
	</BoardDeck>
{/if}

<style>
	.wrap {
		display: flex;
		flex-direction: column;
		gap: 14px;
	}
	.leader {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.lhead {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
	}
	.ltitle {
		font-size: 0.72rem;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.list {
		display: flex;
		flex-direction: column;
	}
	.lrow {
		display: grid;
		grid-template-columns: 2.1em minmax(0, 1fr) auto auto;
		align-items: center;
		gap: 10px;
		padding: 7px 8px;
		border-bottom: 1px solid color-mix(in oklch, var(--color-base-content) 7%, transparent);
	}
	.lrow:last-child {
		border-bottom: 0;
	}
	.list.spread {
		display: block;
		column-width: 30rem;
		column-gap: 32px;
	}
	.spread > .lrow {
		break-inside: avoid;
	}
	.lrow.compact {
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
	.lname {
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.ldetail {
		font-size: 0.72rem;
		color: var(--ink-muted);
		text-align: right;
	}
	.lvalue {
		min-width: 3.4em;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		text-align: right;
		color: var(--ink-primary);
	}
	.muted .lname,
	.muted .lvalue {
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
	.lempty,
	.tied {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.more {
		align-self: flex-start;
		margin-top: auto;
	}
	@media (min-width: 1000px) {
		.leader {
			padding: 12px;
		}
		.lrow.compact {
			grid-template-columns: 1.5em minmax(0, 1fr) auto;
			gap: 6px;
		}
		.compact .lvalue {
			min-width: 0;
		}
	}
	@media (max-width: 560px) {
		.lrow {
			grid-template-columns: 2.1em minmax(0, 1fr) auto;
		}
		.ldetail {
			grid-column: 2 / 4;
			grid-row: 2;
			text-align: left;
		}
	}
</style>
