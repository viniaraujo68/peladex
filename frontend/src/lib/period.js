import { dayTypeParam, dayTypeQuery } from './dayType.js';

/** @param {string|null} value */
function isoDate(value) {
	if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return '';
	const parsed = new Date(`${value}T00:00:00Z`);
	return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(value) ? value : '';
}

/** @param {URLSearchParams} params @returns {{ from: string, to: string }} */
export function periodParam(params) {
	return { from: isoDate(params.get('date_from')), to: isoDate(params.get('date_to')) };
}

/** @param {{ from: string, to: string }} period */
export function periodQuery(period) {
	return [period.from ? `date_from=${period.from}` : '', period.to ? `date_to=${period.to}` : '']
		.filter(Boolean)
		.join('&');
}

/** @param {URLSearchParams} params */
export function viewFilterQuery(params) {
	return [periodQuery(periodParam(params)), dayTypeQuery(dayTypeParam(params))]
		.filter(Boolean)
		.join('&');
}

/** @param {{ from: string, to: string }} range */
export function periodUpdates(range) {
	return { date_from: range.from || null, date_to: range.to || null };
}
