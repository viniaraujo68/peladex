import { formatAverage, formatRate } from './format.svelte.js';
import { t } from './i18n.svelte.js';
import { unitValue } from './metrics.js';

/** @typedef {import('./types.js').PlayerRow} PlayerRow */
/** @typedef {import('./tracking.svelte.js').Tracking} Tracking */
/** @typedef {(value: number|null) => string} Format */

/**
 * @typedef {object} CompareLine
 * @property {string} label
 * @property {string} left
 * @property {string} right
 * @property {number} leftWidth
 * @property {number} rightWidth
 * @property {boolean} leftNegative
 * @property {boolean} rightNegative
 * @property {'a'|'b'|null} winner
 */

/**
 * @param {string} label
 * @param {number|null} left
 * @param {number|null} right
 * @param {Format} format
 * @param {boolean} [lowerWins]
 * @returns {CompareLine}
 */
function compareLine(label, left, right, format, lowerWins = false) {
	const leftBar = Math.abs(left ?? 0);
	const rightBar = Math.abs(right ?? 0);
	const max = Math.max(leftBar, rightBar) || 1;
	const leftText = format(left);
	const rightText = format(right);
	const tied = left === null || right === null || leftText === rightText;
	const leftAhead = lowerWins ? (left ?? 0) < (right ?? 0) : (left ?? 0) > (right ?? 0);
	return {
		label,
		left: leftText,
		right: rightText,
		leftWidth: (leftBar / max) * 100,
		rightWidth: (rightBar / max) * 100,
		leftNegative: (left ?? 0) < 0,
		rightNegative: (right ?? 0) < 0,
		winner: tied ? null : leftAhead ? 'a' : 'b'
	};
}

/** @typedef {'goals'|'assists'|'contributions'|'team_goals'|'goals_conceded'|'goal_difference'} LineKey */

/** @param {Format} format @returns {Format} */
const signed = (format) => (value) => (value !== null && value > 0 ? '+' : '') + format(value);

/** @param {LineKey} key @param {Format} format */
const formatFor = (key, format) => (key === 'goal_difference' ? signed(format) : format);

/**
 * @param {PlayerRow} left
 * @param {PlayerRow} right
 * @param {'match'|'day'} unit
 * @param {Tracking} tracking
 * @returns {CompareLine[]}
 */
export function overallLines(left, right, unit, tracking) {
	const scorers = tracking.trackScorers;
	const assists = scorers && tracking.trackAssists;
	/** @param {LineKey} key @param {boolean} [lowerWins] */
	const perUnit = (key, lowerWins = false) =>
		compareLine(
			t(`compare.perUnit.${key}.${unit}`),
			unitValue(left, key, unit),
			unitValue(right, key, unit),
			formatFor(key, formatAverage),
			lowerWins
		);
	/**
	 * @param {PlayerRow} row
	 * @param {(row: PlayerRow) => number|null} count
	 * @param {(row: PlayerRow) => number} days
	 */
	const shareOfDays = (row, count, days) => {
		const value = count(row);
		if (value === null) return null;
		return days(row) ? value / days(row) : 0;
	};
	/**
	 * @param {string} label
	 * @param {(row: PlayerRow) => number|null} count
	 * @param {(row: PlayerRow) => number} [days]
	 */
	const dayShare = (label, count, days = (row) => row.matchdays) =>
		compareLine(
			label,
			shareOfDays(left, count, days),
			shareOfDays(right, count, days),
			formatRate
		);
	return [
		compareLine(t('compare.metric.win_rate'), left.win_rate, right.win_rate, formatRate),
		compareLine(t('ranking.presence'), left.presence, right.presence, formatRate),
		compareLine(
			t('compare.metric.matches_per_matchday'),
			left.matches_per_matchday,
			right.matches_per_matchday,
			formatAverage
		),
		...(scorers ? [perUnit('goals')] : []),
		...(assists ? [perUnit('assists'), perUnit('contributions')] : []),
		perUnit('team_goals'),
		perUnit('goals_conceded', true),
		perUnit('goal_difference'),
		...(scorers
			? [compareLine(t('compare.metric.goal_share'), left.goal_share, right.goal_share, formatRate)]
			: []),
		dayShare(t('compare.dayShare.titles'), (row) => row.titles),
		...(scorers
			? [
					dayShare(
						t('compare.dayShare.topScorer'),
						(row) => row.top_scorer_matchdays,
						(row) => row.scorer_matchdays
					)
				]
			: []),
		...(assists
			? [
					dayShare(
						t('compare.dayShare.topAssister'),
						(row) => row.top_assister_matchdays,
						(row) => row.assist_matchdays
					)
				]
			: []),
		dayShare(t('compare.dayShare.mvp'), (row) => row.mvp_count)
	];
}

/**
 * @param {PlayerRow} left
 * @param {PlayerRow} right
 * @param {Tracking} tracking
 * @returns {CompareLine[]}
 */
export function duelLines(left, right, tracking) {
	const count = (/** @type {number|null} */ value) => (value === null ? '—' : String(value));
	/**
	 * @param {LineKey} key
	 * @param {string} total
	 * @param {boolean} [lowerWins]
	 */
	const withPerMatch = (key, total, lowerWins = false) => [
		compareLine(
			total,
			unitValue(left, key, 'total'),
			unitValue(right, key, 'total'),
			formatFor(key, count),
			lowerWins
		),
		compareLine(
			t(`compare.perUnit.${key}.match`),
			unitValue(left, key, 'match'),
			unitValue(right, key, 'match'),
			formatFor(key, formatAverage),
			lowerWins
		)
	];
	return [
		compareLine(t('compare.metric.win_rate'), left.win_rate, right.win_rate, formatRate),
		compareLine(t('compare.duel.wins'), left.wins, right.wins, count),
		...(tracking.trackScorers ? withPerMatch('goals', t('compare.duel.goals')) : []),
		...(tracking.trackScorers && tracking.trackAssists
			? [
					...withPerMatch('assists', t('compare.duel.assists')),
					...withPerMatch('contributions', t('compare.duel.contributions'))
				]
			: []),
		...withPerMatch('team_goals', t('compare.duel.teamGoals')),
		...withPerMatch('goals_conceded', t('compare.duel.conceded'), true),
		...withPerMatch('goal_difference', t('compare.duel.goalDifference'))
	];
}
