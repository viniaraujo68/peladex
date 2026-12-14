import { createFormatters } from '@viniaraujo68/plinth/formatters';
import { localeTag } from './i18n.svelte.js';

/**
 * @typedef {import('@viniaraujo68/plinth/formatters').Formatters & {
 *   average: Intl.NumberFormat,
 *   matchdayDate: Intl.DateTimeFormat,
 *   shortDate: Intl.DateTimeFormat,
 *   numericDate: Intl.DateTimeFormat,
 *   numericDateWithYear: Intl.DateTimeFormat
 * }} LocaleFormatters
 */

/** @type {Map<string, LocaleFormatters>} */
const cache = new Map();

/** @param {string} tag */
function formattersFor(tag) {
	const cached = cache.get(tag);
	if (cached) return cached;
	const built = {
		...createFormatters(tag, {
			percent: { maximumFractionDigits: 1 },
			number: { maximumFractionDigits: 2 }
		}),
		average: new Intl.NumberFormat(tag, { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
		matchdayDate: new Intl.DateTimeFormat(tag, { day: '2-digit', month: 'long', year: 'numeric' }),
		shortDate: new Intl.DateTimeFormat(tag, { day: '2-digit', month: 'short' }),
		numericDate: new Intl.DateTimeFormat(tag, { day: '2-digit', month: '2-digit' }),
		numericDateWithYear: new Intl.DateTimeFormat(tag, {
			day: '2-digit',
			month: '2-digit',
			year: '2-digit'
		})
	};
	cache.set(tag, built);
	return built;
}

const active = $derived(formattersFor(localeTag()));

/** @param {number|null|undefined} rate */
export function formatRate(rate) {
	if (rate === null || rate === undefined) return '—';
	return active.percent(rate);
}

/** @param {number|null|undefined} rate */
export function formatRateDelta(rate) {
	if (rate === null || rate === undefined) return '—';
	const sign = rate > 0 ? '+' : '';
	return sign + active.percent(rate);
}

/** @param {number|null|undefined} value */
export function formatNumber(value) {
	if (value === null || value === undefined) return '—';
	return active.number(value);
}

/** @param {number|null|undefined} value */
export function rateClass(value) {
	if (value === null || value === undefined) return '';
	if (value > 0) return 'rate-pos';
	if (value < 0) return 'rate-neg';
	return '';
}

/** @param {string} date */
const localDay = (date) => new Date(date + 'T00:00:00');

/** @param {string|null|undefined} date */
export function formatMatchdayDate(date) {
	if (!date) return '';
	return active.matchdayDate.format(localDay(date));
}

/** @param {string|null|undefined} date */
export function formatShortDate(date) {
	if (!date) return '';
	return active.shortDate.format(localDay(date));
}

/** @param {string|null|undefined} date @param {boolean} withYear */
export function formatNumericDate(date, withYear) {
	if (!date) return '';
	return (withYear ? active.numericDateWithYear : active.numericDate).format(localDay(date));
}

/** @param {number|null|undefined} value */
export function formatAverage(value) {
	if (value === null || value === undefined) return '—';
	return active.average.format(value);
}
