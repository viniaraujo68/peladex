import {
	CUSTOM_PRESET_ID,
	allTime,
	buildRange,
	lastMonth,
	lastMonths,
	thisMonth
} from '@viniaraujo68/plinth/components';
import { matchdayTypeParam, matchdayTypeQuery } from './matchdayType.js';
import { presenceParam, presenceUpdate } from './presence.js';
import { formatNumericDate } from './format.svelte.js';
import { t } from './i18n.svelte.js';

/** @typedef {{ from: string, to: string }} Period */

/** @param {string|null} value */
function isoDate(value) {
	if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return '';
	const parsed = new Date(`${value}T00:00:00Z`);
	return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(value) ? value : '';
}

/** @param {URLSearchParams} params @returns {Period} */
export function periodParam(params) {
	return { from: isoDate(params.get('date_from')), to: isoDate(params.get('date_to')) };
}

/** @param {Period} period */
export function periodQuery(period) {
	return [period.from ? `date_from=${period.from}` : '', period.to ? `date_to=${period.to}` : '']
		.filter(Boolean)
		.join('&');
}

/**
 * @param {URLSearchParams} params
 * @param {import('./types.js').MatchdayType|null} [defaultMatchdayType]
 */
export function viewFilterQuery(params, defaultMatchdayType = null) {
	return [periodQuery(periodParam(params)), matchdayTypeQuery(matchdayTypeParam(params) ?? defaultMatchdayType)]
		.filter(Boolean)
		.join('&');
}

/**
 * @param {URLSearchParams} params
 * @param {import('./types.js').MatchdayType|null} [defaultMatchdayType]
 */
export function viewLinkQuery(params, defaultMatchdayType = null) {
	const unit = params.get('per');
	const presence = presenceUpdate(presenceParam(params));
	return [
		viewFilterQuery(params, defaultMatchdayType),
		unit && `per=${encodeURIComponent(unit)}`,
		presence && `presence=${presence}`
	]
		.filter(Boolean)
		.join('&');
}

/** @param {Period} range */
export function periodUpdates(range) {
	return { date_from: range.from || null, date_to: range.to || null };
}

export function periodPresets() {
	return [
		allTime(t('stats.periodAll'), 'all'),
		thisMonth(t('stats.periodMonth'), 'month'),
		lastMonth(t('stats.periodLastMonth'), 'lastMonth'),
		lastMonths(6, t('stats.period6m'), '6m'),
		lastMonths(12, t('stats.periodYear'), '12m')
	];
}

/**
 * The preset that names `period` today, or `CUSTOM_PRESET_ID` for a pair no preset spells out.
 *
 * @param {Period} period
 * @param {ReturnType<typeof periodPresets>} presets
 */
export function periodSelection(period, presets) {
	const now = Date.now();
	const match = presets.find((preset) => {
		const range = buildRange(preset, now, 'date');
		return range.from === period.from && range.to === period.to;
	});
	return match?.id ?? CUSTOM_PRESET_ID;
}

/** @param {Period} period @param {ReturnType<typeof periodPresets>} presets */
export function periodLabel(period, presets) {
	const preset = presets.find((p) => p.id === periodSelection(period, presets));
	if (preset) return preset.label;
	const thisYear = String(new Date().getFullYear());
	const withYear = [period.from, period.to].some((day) => day && !day.startsWith(thisYear));
	const from = formatNumericDate(period.from, withYear);
	const to = formatNumericDate(period.to, withYear);
	if (!to) return t('period.since', { date: from });
	if (!from) return t('period.until', { date: to });
	return t('period.range', { from, to });
}
