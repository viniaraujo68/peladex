import { competitionRanks } from '@viniaraujo68/plinth/table';
import { formatAverage, formatRate } from './format.svelte.js';
import { t } from './i18n.svelte.js';

/** @typedef {import('./types.js').PlayerRow} PlayerRow */
/** @typedef {'total'|'match'|'day'} Unit */
/**
 * @typedef {'win_rate'|'goals'|'assists'|'contributions'|'goal_share'|'assist_share'
 *   |'top_scorer_matchdays'|'top_assister_matchdays'|'top_contributor_matchdays'
 *   |'titles'|'title_rate'|'mvp_count'|'matchdays'|'matches_per_matchday'|'matches'
 *   |'team_goals'|'goals_conceded'|'goal_difference'|'own_goals'|'best_clean_sheet_streak'} MetricId
 */
/**
 * @typedef {object} Metric
 * @property {MetricId} id
 * @property {'rate'|'count'|'ratio'} kind
 * @property {boolean} perUnit
 * @property {'scorers'|'assists'|null} needs
 * @property {boolean} [lowerWins]
 * @property {boolean} [signed]
 * @property {Unit} [fixedUnit]
 * @property {false} [leaderboard]
 * @property {boolean} [outfield]
 */

/** @type {Unit[]} */
const UNITS = ['total', 'match', 'day'];
/** @type {Unit} */
export const DEFAULT_UNIT = 'match';

/**
 * @typedef {'goals'|'assists'|'contributions'|'team_goals'|'goals_conceded'|'goal_difference'|'own_goals'} UnitField
 */

/** @type {Record<UnitField, Record<Unit, keyof PlayerRow>>} */
const UNIT_FIELDS = {
	goals: { total: 'goals', match: 'goals_per_match', day: 'goals_per_matchday' },
	assists: { total: 'assists', match: 'assists_per_match', day: 'assists_per_matchday' },
	contributions: {
		total: 'contributions',
		match: 'contributions_per_match',
		day: 'contributions_per_matchday'
	},
	team_goals: {
		total: 'team_goals',
		match: 'team_goals_per_match',
		day: 'team_goals_per_matchday'
	},
	goals_conceded: {
		total: 'goals_conceded',
		match: 'goals_conceded_per_match',
		day: 'goals_conceded_per_matchday'
	},
	goal_difference: {
		total: 'goal_difference',
		match: 'goal_difference_per_match',
		day: 'goal_difference_per_matchday'
	},
	own_goals: { total: 'own_goals', match: 'own_goals_per_match', day: 'own_goals_per_matchday' }
};

/** @param {PlayerRow} row @param {UnitField} field @param {Unit} unit @returns {number|null} */
export function unitValue(row, field, unit) {
	return /** @type {number|null} */ (row[UNIT_FIELDS[field][unit]]);
}

/** @typedef {{ matches: number, days: number, qualified: boolean }} Sample */

/** @type {Record<'scorers'|'assists', (row: PlayerRow) => Sample>} */
const COVERED_SAMPLE = {
	scorers: (row) => ({
		matches: row.scorer_matches,
		days: row.scorer_matchdays,
		qualified: row.scorer_qualified
	}),
	assists: (row) => ({
		matches: row.assist_matches,
		days: row.assist_matchdays,
		qualified: row.assist_qualified
	})
};

/** @param {PlayerRow} row @param {Metric} metric @returns {Sample} */
export function metricSample(row, metric) {
	if (metric.needs === null) {
		return { matches: row.matches, days: row.matchdays, qualified: row.qualified };
	}
	return COVERED_SAMPLE[metric.id === 'contributions' ? 'scorers' : metric.needs](row);
}

/** @type {Metric[]} */
const METRICS = [
	{ id: 'win_rate', kind: 'rate', perUnit: false, needs: null },
	{ id: 'goals', kind: 'count', perUnit: true, needs: 'scorers' },
	{ id: 'assists', kind: 'count', perUnit: true, needs: 'assists' },
	{ id: 'contributions', kind: 'count', perUnit: true, needs: 'assists' },
	{ id: 'top_scorer_matchdays', kind: 'count', perUnit: false, needs: 'scorers' },
	{ id: 'top_assister_matchdays', kind: 'count', perUnit: false, needs: 'assists' },
	{ id: 'top_contributor_matchdays', kind: 'count', perUnit: false, needs: 'assists' },
	{ id: 'goal_share', kind: 'rate', perUnit: false, needs: 'scorers' },
	{ id: 'assist_share', kind: 'rate', perUnit: false, needs: 'assists' },
	{ id: 'team_goals', kind: 'count', perUnit: true, needs: null, fixedUnit: 'match' },
	{
		id: 'goals_conceded',
		kind: 'count',
		perUnit: true,
		needs: null,
		lowerWins: true,
		fixedUnit: 'match'
	},
	{
		id: 'goal_difference',
		kind: 'count',
		perUnit: true,
		needs: null,
		signed: true
	},
	{ id: 'own_goals', kind: 'count', perUnit: true, needs: 'scorers', leaderboard: false },
	{ id: 'best_clean_sheet_streak', kind: 'count', perUnit: false, needs: null },
	{ id: 'titles', kind: 'count', perUnit: false, needs: null },
	{ id: 'title_rate', kind: 'rate', perUnit: false, needs: null },
	{ id: 'mvp_count', kind: 'count', perUnit: false, needs: null },
	{ id: 'matchdays', kind: 'count', perUnit: false, needs: null },
	{ id: 'matches_per_matchday', kind: 'ratio', perUnit: false, needs: null, outfield: true },
	{ id: 'matches', kind: 'count', perUnit: false, needs: null, outfield: true }
];

/** @param {string|null|undefined} value @returns {Unit} */
export function parseUnit(value) {
	return UNITS.includes(/** @type {Unit} */ (value)) ? /** @type {Unit} */ (value) : DEFAULT_UNIT;
}

/** @param {import('./tracking.svelte.js').Tracking} tracking */
export function availableMetrics(tracking) {
	return METRICS.filter((metric) => {
		if (metric.leaderboard === false) return false;
		if (metric.needs === 'scorers') return tracking.trackScorers;
		if (metric.needs === 'assists') return tracking.trackScorers && tracking.trackAssists;
		return true;
	});
}

/** @param {MetricId} id */
export function metricById(id) {
	return METRICS.find((metric) => metric.id === id) ?? METRICS[0];
}

/** @param {Metric} metric @param {Unit} unit */
export function isAverage(metric, unit) {
	unit = metric.fixedUnit ?? unit;
	return metric.kind === 'rate' || metric.kind === 'ratio' || (metric.perUnit && unit !== 'total');
}

/** @param {PlayerRow} row @param {Metric} metric @param {Unit} unit @returns {number|null} */
export function metricValue(row, metric, unit) {
	unit = metric.fixedUnit ?? unit;
	if (metric.perUnit) return unitValue(row, /** @type {UnitField} */ (metric.id), unit);
	if (metric.outfield) {
		return row[metric.id === 'matches' ? 'outfield_matches' : 'outfield_matches_per_matchday'];
	}
	return /** @type {number|null} */ (row[metric.id]);
}

/** @param {PlayerRow} row @param {Metric} metric @param {Unit} unit */
export function comparableValue(row, metric, unit) {
	if (metric.lowerWins && row.matches === 0) return null;
	return metricValue(row, metric, unit);
}

/** @param {PlayerRow} row @param {Metric} metric @param {Unit} unit */
export function rankValue(row, metric, unit) {
	if ((metric.lowerWins || isAverage(metric, unit)) && !metricSample(row, metric).qualified) {
		return null;
	}
	return comparableValue(row, metric, unit);
}

/** @param {number|null} value @param {Metric} metric @param {Unit} unit */
export function formatMetric(value, metric, unit) {
	unit = metric.fixedUnit ?? unit;
	if (metric.kind === 'rate') return formatRate(value);
	if (metric.kind === 'ratio') return formatAverage(value);
	if (value === null || value === undefined) return '—';
	const text = metric.perUnit && unit !== 'total' ? formatAverage(value) : String(value);
	return metric.signed && value > 0 ? `+${text}` : text;
}

/** @param {Metric} metric @param {Unit} unit */
export function metricTitle(metric, unit) {
	const label = t(`metric.${metric.id}`);
	if (!metric.perUnit) return label;
	return t('common.withNote', { label, note: t(`unit.note.${metric.fixedUnit ?? unit}`) });
}

/** @typedef {{ id: 'matchesGroup'|'titlesGroup', variants: MetricId[] }} VariantGroup */

/** @type {VariantGroup[]} */
export const VARIANT_GROUPS = [
	{ id: 'matchesGroup', variants: ['matches_per_matchday', 'matches'] },
	{ id: 'titlesGroup', variants: ['titles', 'title_rate'] }
];

/** @param {MetricId} id @returns {VariantGroup|null} */
export function variantGroup(id) {
	return VARIANT_GROUPS.find((group) => group.variants.includes(id)) ?? null;
}

/** @param {VariantGroup} group */
export function variantOptions(group) {
	return group.variants.map((id) => ({ id, label: t(`metric.variant.${id}`) }));
}

/** @param {Unit[]} [units] */
export function unitOptions(units = UNITS) {
	return units.map((id) => ({ id, label: unitLabel(id) }));
}

/** @param {Unit} unit */
export function unitLabel(unit) {
	return t(`unit.${unit}`);
}

/** @param {PlayerRow} row @param {Metric} metric */
export function metricDetail(row, metric) {
	const sample = metricSample(row, metric);
	if (metric.needs !== null && sample.days === 0) return '';
	const matches = t('common.matches', { count: sample.matches });
	const days = t('common.days', { count: sample.days });
	if (metric.id === 'win_rate') {
		return t('metric.detailRate', { wins: row.wins, draws: row.draws, losses: row.losses });
	}
	if (metric.id === 'goal_share') {
		return t('metric.detailShare', { value: row.goals ?? 0, total: row.scorer_team_goals });
	}
	if (metric.id === 'goal_difference') {
		return t('metric.detailDifference', {
			scored: row.team_goals,
			count: row.goals_conceded,
			matches
		});
	}
	if (metric.id === 'assist_share') {
		return t('metric.detailShare', { value: row.assists ?? 0, total: row.assist_team_goals });
	}
	if (metric.id === 'contributions' && row.assist_matches !== row.scorer_matches) {
		const goals = t('metric.detail.goals', { count: row.goals ?? 0, matches });
		if (row.assists === null) return goals;
		const assists = t('metric.detail.assists', {
			count: row.assists,
			matches: t('common.matches', { count: row.assist_matches })
		});
		return t('metric.detailSum', { first: goals, second: assists });
	}
	if (metric.perUnit) {
		const total = unitValue(row, /** @type {UnitField} */ (metric.id), 'total') ?? 0;
		return t(`metric.detail.${metric.id}`, { count: total, matches, days });
	}
	if (
		metric.id === 'top_scorer_matchdays' ||
		metric.id === 'top_assister_matchdays' ||
		metric.id === 'top_contributor_matchdays'
	) {
		return t('metric.detailDayLeader', { count: row[metric.id] ?? 0, days });
	}
	if (metric.id === 'titles') {
		return t('metric.detailTitles', { rate: formatRate(row.title_rate), days });
	}
	if (metric.id === 'title_rate') {
		return t('metric.detailTitleRate', { count: row.titles, days });
	}
	if (metric.id === 'matchdays') return t('metric.detailPresence', { rate: formatRate(row.presence) });
	if (metric.id === 'matches_per_matchday' || metric.id === 'matches') {
		return metric.outfield
			? t('metric.detailMatches', {
					count: row.outfield_matches,
					days: t('common.days', { count: row.outfield_matchdays })
				})
			: t('metric.detailMatches', { count: row.matches, days });
	}
	return t('metric.detailDays', { count: row.matchdays });
}

/** @param {import('./types.js').FormEntry[]} form */
export function formScore(form) {
	return form.reduce(
		(sum, entry) => sum + entry.teams - entry.position + (entry.champion ? 1 : 0),
		0
	);
}

/**
 * @param {PlayerRow[]} rows
 * @param {Metric} metric
 * @param {Unit} unit
 * @param {string} locale
 */
export function rankRows(rows, metric, unit, locale) {
	const byName = (/** @type {PlayerRow} */ a, /** @type {PlayerRow} */ b) =>
		a.name.localeCompare(b.name, locale);
	rows = metric.outfield ? rows.filter((row) => row.outfield_matches > 0) : rows;
	rows = metric.needs === null ? rows : rows.filter((row) => metricSample(row, metric).days > 0);
	const ranked = rows.filter((row) => rankValue(row, metric, unit) !== null);
	const unranked = rows.filter((row) => rankValue(row, metric, unit) === null);
	const sign = metric.lowerWins ? -1 : 1;
	const value = (/** @type {PlayerRow} */ row) => sign * (metricValue(row, metric, unit) ?? -1);
	ranked.sort((a, b) => value(b) - value(a) || b.matches - a.matches || byName(a, b));
	unranked.sort((a, b) => value(b) - value(a) || b.matches - a.matches || byName(a, b));
	return {
		ranked,
		ranks: competitionRanks(ranked, (row) => rankValue(row, metric, unit), locale),
		unranked
	};
}
