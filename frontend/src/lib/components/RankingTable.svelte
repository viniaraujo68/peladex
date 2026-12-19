<script>
	import { SINGLE_MATCH_UNITS, getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { untrack } from 'svelte';
	import { SegmentedControl } from '@viniaraujo68/plinth/components';
	import {
		DataTable,
		competitionRanks,
		emptyFilter,
		filterRows,
		sortRows,
		sortValue
	} from '@viniaraujo68/plinth/table';
	import { filterLabels } from '$lib/filterLabels.js';
	import { formatNumber, formatRate } from '$lib/format.svelte.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { rowLinks } from '$lib/rowLinks.js';
	import {
		comparableValue,
		formScore,
		formatMetric,
		isAverage,
		metricById,
		metricValue,
		metricSample,
		rankValue,
		unitOptions,
		unitValue
	} from '$lib/metrics.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import FormDots from './FormDots.svelte';
	import Icon from './Icon.svelte';
	import RankMove from './RankMove.svelte';
	import SideDot from './SideDot.svelte';

	const tracking = getTracking();

	/**
	 * @type {{
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   previousRanking: import('$lib/types.js').PlayerRow[],
	 *   playerHref?: (playerId: number) => string,
	 *   unit: import('$lib/metrics.js').Unit,
	 *   onUnit?: (unit: import('$lib/metrics.js').Unit) => void,
	 *   sort: import('@viniaraujo68/plinth/table').SortState,
	 *   onSort: (sort: import('@viniaraujo68/plinth/table').SortState) => void,
	 *   only?: number[]|null,
	 *   sideOf?: (playerId: number) => 'a'|'b'|null,
	 *   storageKey?: string,
	 *   filtersFor?: (
	 *     columns: import('@viniaraujo68/plinth/table').Column<import('$lib/types.js').PlayerRow>[]
	 *   ) => import('@viniaraujo68/plinth/table').FilterGroup,
	 *   onFilters?: (filters: import('@viniaraujo68/plinth/table').FilterGroup) => void
	 * }}
	 */
	let {
		ranking,
		previousRanking,
		playerHref,
		unit: requestedUnit,
		onUnit,
		sort,
		onSort,
		only = null,
		sideOf = () => null,
		storageKey = 'peladex:ranking-columns',
		filtersFor,
		onFilters
	} = $props();

	/** @typedef {import('$lib/types.js').PlayerRow} Row */
	/** @typedef {import('$lib/metrics.js').MetricId} MetricId */
	/** @typedef {import('$lib/metrics.js').UnitField} UnitField */

	const PODIUM = 3;
	const METRIC_COLUMNS = /** @type {MetricId[]} */ ([
		'win_rate',
		'goals',
		'assists',
		'contributions',
		'own_goals',
		'team_goals',
		'goals_conceded',
		'goal_difference',
		'goal_share',
		'top_scorer_matchdays',
		'top_assister_matchdays',
		'top_contributor_matchdays',
		'titles',
		'mvp_count',
		'matchdays'
	]);

	const showGoals = $derived(tracking.trackScorers);
	const showAssists = $derived(tracking.trackScorers && tracking.trackAssists);

	const dayView = getMatchdayTypeView();
	const unit = $derived(visibleUnit(requestedUnit, dayView.single));
	const unitChoices = $derived(unitOptions(dayView.single ? SINGLE_MATCH_UNITS : undefined));

	/** @param {MetricId} id @returns {import('$lib/metrics.js').Metric} */
	const asColumn = (id) => ({ ...metricById(id), fixedUnit: undefined, outfield: false });

	const matchesMetric = $derived(asColumn(unit === 'day' ? 'matches_per_matchday' : 'matches'));

	/** @type {Map<string, import('$lib/metrics.js').Metric>} */
	const TABLE_METRICS = new Map(METRIC_COLUMNS.map((id) => [id, asColumn(id)]));

	/** @param {MetricId} id @returns {import('$lib/metrics.js').Metric} */
	const tableMetric = (id) => TABLE_METRICS.get(id) ?? asColumn(id);

	/** @param {string} key */
	function asMetric(key) {
		if (key === 'matches') return matchesMetric;
		return TABLE_METRICS.get(key) ?? null;
	}

	/** @param {Row} r @param {number|null} value */
	const gated = (r, value) => (r.qualified ? value : null);

	/** @type {Record<string, (r: Row) => string>} */
	const text = $derived({
		title_rate: (r) => formatRate(r.title_rate),
		presence: (r) => formatRate(r.presence),
		name: (r) => r.name
	});

	/** @param {string} key @param {Row} r */
	function display(key, r) {
		const metric = asMetric(key);
		if (metric) return formatMetric(metricValue(r, metric, unit), metric, unit);
		return (text[key] ?? text.name)(r);
	}

	/** @param {string} key @param {Row} r */
	function dimmed(key, r) {
		const metric = asMetric(key);
		if (metric?.lowerWins) return rankValue(r, metric, unit) === null;
		if (metric) return isAverage(metric, unit) && !metricSample(r, metric).qualified;
		return key === 'title_rate' && !r.qualified;
	}

	/** @param {Row} r */
	function cardSub(r) {
		const attendance = t('ranking.cardSub', {
			days: t('common.days', { count: r.matchdays }),
			matches: t('common.matches', { count: r.matches })
		});
		if (!showGoals || r.goals === null) return attendance;
		const goals = r.assists !== null
			? t('short.goalsAssists', { goals: r.goals, assists: r.assists })
			: t('ranking.goalCount', { count: r.goals });
		return `${attendance}, ${goals}`;
	}

	/** @param {MetricId} id */
	function perUnitLabel(id) {
		const base = t(`ranking.${id}`);
		return unit === 'total' ? base : `${base}/${t(`unit.short.${unit}`)}`;
	}

	/** @param {MetricId} id @returns {(r: Row) => number|null} */
	const byMetric = (id) => (r) => rankValue(r, tableMetric(id), unit);

	/**
	 * `value` as its cell prints it: scaled (a rate is shown in percent) and rounded to the digits
	 * shown, so a filter of "≥ 60" keeps the player whose cell reads 60%, whatever the decimals
	 * behind it.
	 *
	 * @param {number|null|undefined} value @param {number} scale @param {number} digits
	 */
	function asShown(value, scale, digits) {
		if (value === null || value === undefined) return null;
		const factor = 10 ** digits;
		return Math.round(value * scale * factor) / factor;
	}

	/**
	 * A number filter on what a cell shows, typed the way it is read: a rate in percent, an
	 * average with its two decimals, a count in whole steps.
	 *
	 * @param {(r: Row) => number|null|undefined} read
	 * @param {'rate'|'average'|'count'} kind
	 * @returns {import('@viniaraujo68/plinth/table').NumberFilter<Row>}
	 */
	function numberFilter(read, kind) {
		if (kind === 'rate') {
			return {
				kind: 'number',
				min: 0,
				max: 100,
				value: (r) => asShown(read(r), 100, 1),
				format: (value) => formatRate(value / 100)
			};
		}
		if (kind === 'average') {
			return { kind: 'number', min: 0, value: (r) => asShown(read(r), 1, 2), format: formatNumber };
		}
		return { kind: 'number', min: 0, step: 1, value: read, format: formatNumber };
	}

	/*
	 * Every player this table has shown, not only the current period's: a player picked under
	 * "Tudo" stays a valid pick in a month they missed, and the filter then shows no row for them
	 * instead of quietly letting everyone through.
	 */
	/** @type {Map<string, string>} */
	const seenPlayers = new Map();
	const playerOptions = $derived.by(() => {
		for (const r of [...ranking, ...previousRanking]) seenPlayers.set(String(r.player_id), r.name);
		return [...seenPlayers]
			.map(([value, label]) => ({ value, label }))
			.sort((a, b) => a.label.localeCompare(b.label, localeTag()));
	});

	/** @param {MetricId} id */
	function metricFilter(id) {
		const metric = tableMetric(id);
		const kind = metric.kind === 'rate' ? 'rate' : isAverage(metric, unit) ? 'average' : 'count';
		return numberFilter((r) => metricValue(r, metric, unit), kind);
	}

	/** @type {import('@viniaraujo68/plinth/table').Column<Row>[]} */
	const columns = $derived([
		{
			key: 'rank',
			label: '#',
			sortable: false,
			align: 'center',
			class: 'w-12',
			cell: rankCell,
			hideable: false,
			resizable: false
		},
		{
			key: 'name',
			label: t('ranking.player'),
			class: 'font-semibold',
			cell: nameCell,
			hideable: false,
			minWidth: 80,
			filter: {
				kind: 'choice',
				options: playerOptions,
				value: (/** @type {Row} */ r) => String(r.player_id)
			}
		},
		{
			key: 'win_rate',
			label: t('ranking.winRate'),
			numeric: true,
			sortBy: byMetric('win_rate'),
			cell: winRateCell,
			filter: metricFilter('win_rate')
		},
		{
			key: 'recent_win_rate',
			label: t('ranking.form'),
			numeric: true,
			sortBy: (/** @type {Row} */ r) => (r.recent_form.length ? formScore(r.recent_form) : null),
			cell: formCell
		},
		{
			key: 'matchdays',
			label: t('ranking.matchdays'),
			numeric: true,
			filter: metricFilter('matchdays')
		},
		{
			key: 'matches',
			label:
				unit === 'day' ? `${t('ranking.matches')}/${t('unit.short.day')}` : t('ranking.matches'),
			numeric: true,
			sortBy: (/** @type {Row} */ r) => rankValue(r, matchesMetric, unit),
			cell: matchesCell,
			filter: metricFilter(matchesMetric.id)
		},
		{
			key: 'presence',
			label: t('ranking.presence'),
			numeric: true,
			cell: presenceCell,
			filter: numberFilter((r) => r.presence, 'rate')
		},
		...(showGoals
			? [
					{
						key: 'goals',
						label: perUnitLabel('goals'),
						numeric: true,
						sortBy: byMetric('goals'),
						cell: goalsCell,
						filter: metricFilter('goals')
					}
				]
			: []),
		...(showAssists
			? [
					{
						key: 'assists',
						label: perUnitLabel('assists'),
						numeric: true,
						sortBy: byMetric('assists'),
						cell: assistsCell,
						filter: metricFilter('assists')
					},
					{
						key: 'contributions',
						label: perUnitLabel('contributions'),
						numeric: true,
						sortBy: byMetric('contributions'),
						cell: contributionsCell,
						filter: metricFilter('contributions')
					}
				]
			: []),
		...(showGoals
			? [
					{
						key: 'own_goals',
						label: perUnitLabel('own_goals'),
						numeric: true,
						sortBy: byMetric('own_goals'),
						cell: ownGoalsCell,
						filter: metricFilter('own_goals')
					}
				]
			: []),
		{
			key: 'team_goals',
			label: perUnitLabel('team_goals'),
			numeric: true,
			sortBy: byMetric('team_goals'),
			cell: teamGoalsCell,
			filter: metricFilter('team_goals')
		},
		{
			key: 'goals_conceded',
			label: perUnitLabel('goals_conceded'),
			numeric: true,
			defaultSortDirection: 'asc',
			sortBy: byMetric('goals_conceded'),
			cell: concededCell,
			filter: metricFilter('goals_conceded')
		},
		{
			key: 'goal_difference',
			label: perUnitLabel('goal_difference'),
			numeric: true,
			sortBy: byMetric('goal_difference'),
			cell: goalDifferenceCell,
			filter: metricFilter('goal_difference')
		},
		...(showGoals
			? [
					{
						key: 'goal_share',
						label: t('ranking.goal_share'),
						numeric: true,
						sortBy: byMetric('goal_share'),
						cell: goalShareCell,
						filter: metricFilter('goal_share')
					},
					{
						key: 'top_scorer_matchdays',
						label: t('ranking.top_scorer_matchdays'),
						numeric: true,
						cell: topScorerCell,
						filter: metricFilter('top_scorer_matchdays')
					}
				]
			: []),
		...(showAssists
			? [
					{
						key: 'top_assister_matchdays',
						label: t('ranking.top_assister_matchdays'),
						numeric: true,
						cell: topAssisterCell,
						filter: metricFilter('top_assister_matchdays')
					},
					{
						key: 'top_contributor_matchdays',
						label: t('ranking.top_contributor_matchdays'),
						numeric: true,
						cell: topContributorCell,
						filter: metricFilter('top_contributor_matchdays')
					}
				]
			: []),
		{ key: 'titles', label: t('ranking.titles'), numeric: true, filter: metricFilter('titles') },
		{
			key: 'title_rate',
			label: t('ranking.titleRate'),
			numeric: true,
			sortBy: (/** @type {Row} */ r) => gated(r, r.title_rate),
			cell: titleRateCell,
			filter: numberFilter((r) => r.title_rate, 'rate')
		},
		{ key: 'mvp_count', label: t('ranking.mvp'), numeric: true, filter: metricFilter('mvp_count') }
	]);

	/*
	 * The filters live here while they are edited and in the URL once they change, through the
	 * caller: a filter bar holds states the URL cannot, like a group with nothing in it yet. Read
	 * once — the table remounts with the tab, and reads the URL again then.
	 */
	let filters = $state(untrack(() => filtersFor?.(columns) ?? emptyFilter()));

	/** @param {import('@viniaraujo68/plinth/table').FilterGroup} next */
	function setFilters(next) {
		filters = next;
		onFilters?.(next);
	}

	const winRateColumn = $derived(
		/** @type {import('@viniaraujo68/plinth/table').Column<Row>} */ (
			columns.find((c) => c.key === 'win_rate')
		)
	);
	const activeColumn = $derived(columns.find((c) => c.key === sort.key) ?? winRateColumn);
	const rankColumn = $derived(activeColumn.numeric ? activeColumn : winRateColumn);

	/** @param {readonly Row[]} rows */
	function positionsOf(rows) {
		const direction = rankColumn.defaultSortDirection ?? 'desc';
		const ordered = sortRows(rows, rankColumn, direction, localeTag());
		const positions = competitionRanks(ordered, (r) => sortValue(rankColumn, r), localeTag());
		return new Map(ordered.map((r, i) => [r.player_id, positions[i]]));
	}

	/**
	 * What the active column compares before a too-short history blanks it out, so the players
	 * below the qualifying line keep the chosen order among themselves instead of the API's.
	 *
	 * @param {string} key @param {Row} r
	 */
	function ungatedValue(key, r) {
		if (key === 'title_rate') return r.title_rate;
		const metric = asMetric(key);
		return metric ? comparableValue(r, metric, unit) : null;
	}

	const rows = $derived.by(() => {
		const shown = only ? ranking.filter((r) => only.includes(r.player_id)) : ranking;
		const key = sort.key;
		if (!asMetric(key) && key !== 'title_rate') return shown;
		return sortRows(shown, { key, label: key, sortBy: (r) => ungatedValue(key, r) }, sort.direction);
	});
	const overallRanks = $derived(positionsOf(ranking));
	const filteredRanking = $derived(filterRows(ranking, columns, filters));
	const ranks = $derived(
		filteredRanking.length === ranking.length ? overallRanks : positionsOf(filteredRanking)
	);
	const previousRanks = $derived(positionsOf(previousRanking));
	const showMovement = $derived(previousRanking.length > 0);

	/** @param {Row} r */
	const rankOf = (r) => overallRanks.get(r.player_id) ?? null;

	/** @param {Row} r */
	function overallBesideRank(r) {
		const overall = rankOf(r);
		return overall !== null && overall !== ranks.get(r.player_id) ? overall : null;
	}
	/** @param {Row} r */
	const previousOf = (r) => previousRanks.get(r.player_id) ?? null;

	/** @param {Row} r */
	function tier(r) {
		const rank = ranks.get(r.player_id);
		return rank !== null && rank !== undefined && rank <= PODIUM ? String(rank) : undefined;
	}
</script>

{#snippet valueCell(/** @type {string} */ key, /** @type {Row} */ r)}
	{@const metric = asMetric(key)}
	{@const total = metric?.perUnit ? unitValue(r, /** @type {UnitField} */ (metric.id), 'total') : null}
	<span class:dim={dimmed(key, r)}>
		{display(key, r)}
		{#if metric && total !== null && (metric.fixedUnit ?? unit) !== 'total'}
			<small class="total">{total}</small>
		{/if}
	</span>
{/snippet}

{#snippet overallRank(/** @type {Row} */ r)}
	{@const overall = overallBesideRank(r)}
	{#if overall !== null}
		<small class="overall" title={t('ranking.overallRank', { rank: overall })}>
			{t('ranking.overallRankShort', { rank: overall })}
		</small>
	{/if}
{/snippet}

{#snippet rankCell(/** @type {Row} */ r)}
	<span class="rankcell">
		<span class="rank" data-tier={tier(r)}>{ranks.get(r.player_id) ?? '—'}</span>
		{@render overallRank(r)}
	</span>
{/snippet}

{#snippet nameCell(/** @type {Row} */ r)}
	<span class="namecell">
		<SideDot side={sideOf(r.player_id)} />
		{#if playerHref}
			<a class="pname link-hover" class:dim={!r.qualified} href={playerHref(r.player_id)}>{r.name}</a>
		{:else}
			<span class="pname" class:dim={!r.qualified}>{r.name}</span>
		{/if}
		{#if showMovement}<RankMove rank={rankOf(r)} previous={previousOf(r)} />{/if}
	</span>
{/snippet}

{#snippet winRateCell(/** @type {Row} */ r)}
	<span class="rate">{@render valueCell('win_rate', r)}</span>
{/snippet}

{#snippet formCell(/** @type {Row} */ r)}
	<FormDots form={r.recent_form} />
{/snippet}

{#snippet matchesCell(/** @type {Row} */ r)}
	<span class:dim={dimmed('matches', r)}>
		{display('matches', r)}
		{#if unit === 'day'}<small class="total">{r.matches}</small>{/if}
	</span>
{/snippet}

{#snippet presenceCell(/** @type {Row} */ r)}
	{@render valueCell('presence', r)}
{/snippet}

{#snippet goalsCell(/** @type {Row} */ r)}
	{@render valueCell('goals', r)}
{/snippet}

{#snippet assistsCell(/** @type {Row} */ r)}
	{@render valueCell('assists', r)}
{/snippet}

{#snippet contributionsCell(/** @type {Row} */ r)}
	{@render valueCell('contributions', r)}
{/snippet}

{#snippet goalShareCell(/** @type {Row} */ r)}
	{@render valueCell('goal_share', r)}
{/snippet}

{#snippet topScorerCell(/** @type {Row} */ r)}
	{@render valueCell('top_scorer_matchdays', r)}
{/snippet}

{#snippet topAssisterCell(/** @type {Row} */ r)}
	{@render valueCell('top_assister_matchdays', r)}
{/snippet}

{#snippet topContributorCell(/** @type {Row} */ r)}
	{@render valueCell('top_contributor_matchdays', r)}
{/snippet}

{#snippet teamGoalsCell(/** @type {Row} */ r)}
	{@render valueCell('team_goals', r)}
{/snippet}

{#snippet concededCell(/** @type {Row} */ r)}
	{@render valueCell('goals_conceded', r)}
{/snippet}

{#snippet goalDifferenceCell(/** @type {Row} */ r)}
	{@render valueCell('goal_difference', r)}
{/snippet}

{#snippet ownGoalsCell(/** @type {Row} */ r)}
	{@render valueCell('own_goals', r)}
{/snippet}

{#snippet titleRateCell(/** @type {Row} */ r)}
	{@render valueCell('title_rate', r)}
{/snippet}

{#snippet playerCard(/** @type {Row} */ r)}
	<div class="rcard">
		<span class="rc-rankbox">
			<span class="rank rc-rank" data-tier={tier(r)}>{ranks.get(r.player_id) ?? '—'}</span>
			{@render overallRank(r)}
		</span>
		<div class="rc-mid">
			<span class="rc-name" class:dim={!r.qualified}>
				<SideDot side={sideOf(r.player_id)} />
				{#if playerHref}
					<a class="link-hover" href={playerHref(r.player_id)}>{r.name}</a>
				{:else}
					{r.name}
				{/if}
				{#if showMovement}<RankMove rank={rankOf(r)} previous={previousOf(r)} />{/if}
				{#if r.mvp_count > 0}
					<span class="rc-mvp" title={t('ranking.mvp')}>
						<Icon name="star" class="size-3" />{r.mvp_count}
					</span>
				{/if}
			</span>
			{#if activeColumn.key !== 'recent_win_rate'}<FormDots form={r.recent_form} />{/if}
			<span class="rc-sub">{cardSub(r)}</span>
		</div>
		<span class="rc-value">
			{#if activeColumn.key === 'recent_win_rate'}
				<FormDots form={r.recent_form} />
			{:else}
				<span class="rc-rate" class:dim={dimmed(activeColumn.key, r)}>
					{display(activeColumn.key === 'name' ? 'win_rate' : activeColumn.key, r)}
				</span>
			{/if}
			<span class="rc-label">
				{activeColumn.key === 'name' ? t('ranking.winRate') : activeColumn.label}
			</span>
		</span>
	</div>
{/snippet}

{#snippet noMatch()}
	<div class="px-5 py-10 text-center text-base-content/65">{t('ranking.noMatch')}</div>
{/snippet}

{#snippet unitBar()}
	<SegmentedControl
		options={unitChoices}
		value={unit}
		label={t('unit.label')}
		onchange={(id) => onUnit?.(/** @type {import('$lib/metrics.js').Unit} */ (id))}
	/>
{/snippet}

{#if rows.length === 0}
	<div class="px-5 py-12 text-center text-base-content/65">{t('ranking.empty')}</div>
{:else}
	<div class="ranking" {@attach rowLinks}>
		<DataTable
			{rows}
			{columns}
			rowKey={(r) => r.player_id}
			bind:sort={() => sort, (value) => value && onSort(value)}
			bind:filters={() => filters, setFilters}
			filterBar={onFilters !== undefined}
			filterLabels={filterLabels()}
			empty={noMatch}
			locale={localeTag()}
			label={t('tab.ranking')}
			sortLabel={(column) => t('ranking.sortByColumn', { column: column.label })}
			sortMenuLabel={t('players.sortBy')}
			sortDirectionLabel={(direction) => t(`sort.${direction}`)}
			card={playerCard}
			toolbar={onUnit ? unitBar : undefined}
			{storageKey}
			resizable
			columnsLabel={t('columns.menu')}
			resetColumnsLabel={t('columns.reset')}
			moveColumnLabel={(column, direction) =>
				t(direction === 'up' ? 'columns.moveUp' : 'columns.moveDown', { column: column.label })}
			resizeLabel={(column) => t('columns.resize', { column: column.label })}
		/>
	</div>
{/if}

<style>
	.ranking {
		display: flex;
		flex-direction: column;
		gap: 12px;
	}
	.ranking :global(.table) {
		--table-ink-muted: var(--ink-muted);
	}
	.ranking :global(.plinth-table-filters) {
		flex-basis: 0;
	}
	.ranking :global(tbody tr) {
		cursor: pointer;
	}
	@media (max-width: 714px) {
		.ranking {
			gap: 4px;
		}
		.ranking :global(.plinth-table-columns) {
			display: none;
		}
	}
	@media (min-width: 715px) {
		.ranking :global(.plinth-table-wrap) {
			max-height: calc(100dvh - var(--sticky-offset) - 1rem);
			overflow: auto;
		}
		.ranking :global(.plinth-table) {
			overflow: clip;
		}
		.ranking :global(.plinth-table thead th.plinth-head) {
			position: sticky;
			top: 0;
			z-index: 2;
			background: var(--color-base-100);
		}
		.ranking :global(.plinth-table th),
		.ranking :global(.plinth-table td) {
			padding-inline: 0.5rem;
		}
	}
	.rank {
		display: inline-grid;
		place-items: center;
		min-width: 1.55em;
		min-height: 1.55em;
		padding: 0 0.3em;
		border-radius: 999px;
		font-size: 0.95rem;
		font-variant-numeric: tabular-nums;
		line-height: 1;
		color: var(--ink-muted);
	}
	.rank[data-tier] {
		font-weight: 700;
		color: var(--ink-primary);
		box-shadow: inset 0 0 0 1px color-mix(in oklch, var(--color-primary) 32%, transparent);
	}
	.rank[data-tier='2'] {
		background: color-mix(in oklch, var(--color-primary) 15%, transparent);
	}
	.rank[data-tier='1'] {
		background: var(--color-primary);
		color: var(--color-primary-content);
		box-shadow: none;
	}
	.rankcell {
		display: inline-flex;
		align-items: baseline;
		gap: 3px;
		white-space: nowrap;
	}
	.overall {
		font-size: 0.68rem;
		font-variant-numeric: tabular-nums;
		color: var(--ink-muted);
	}
	.namecell {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		white-space: nowrap;
	}
	.pname {
		overflow-wrap: anywhere;
	}
	.rate {
		font-weight: 600;
		color: var(--ink-primary);
	}
	.dim {
		color: var(--ink-muted);
		font-weight: 400;
	}
	.total {
		margin-left: 4px;
		font-size: 0.7em;
		color: var(--ink-muted);
	}
	.rcard {
		display: flex;
		align-items: center;
		gap: 12px;
	}
	.rc-rankbox {
		display: flex;
		flex: none;
		flex-direction: column;
		align-items: center;
	}
	.rc-rank {
		font-size: 1rem;
	}
	.rc-mid {
		display: flex;
		flex-direction: column;
		gap: 2px;
		min-width: 0;
		flex: 1;
	}
	.rc-name {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-weight: 700;
		overflow-wrap: anywhere;
	}
	.rc-mvp {
		display: inline-flex;
		align-items: center;
		gap: 2px;
		font-size: 0.7rem;
		font-weight: 600;
		color: var(--ink-primary);
	}
	.rc-sub {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.rc-value {
		display: flex;
		flex-direction: column;
		align-items: flex-end;
		gap: 1px;
	}
	.rc-rate {
		font-size: 1.05rem;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		color: var(--ink-primary);
	}
	.rc-rate.dim {
		color: var(--ink-muted);
		font-weight: 500;
	}
	.rc-label {
		font-size: 0.66rem;
		color: var(--ink-muted);
		white-space: nowrap;
	}
</style>
