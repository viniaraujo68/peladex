import { getContext, setContext } from 'svelte';
import { t } from './i18n.svelte.js';

/** @typedef {import('./types.js').MatchdayType} MatchdayType */

/** @type {MatchdayType[]} */
export const MATCHDAY_TYPES = ['winner_stays_on', 'single', 'all'];

/** @param {URLSearchParams} params @returns {MatchdayType|null} */
export function matchdayTypeParam(params) {
	const value = /** @type {MatchdayType} */ (params.get('matchday_type'));
	return MATCHDAY_TYPES.includes(value) ? value : null;
}

/** @param {MatchdayType|null} matchdayType */
export function matchdayTypeQuery(matchdayType) {
	return matchdayType ? `matchday_type=${matchdayType}` : '';
}

/** @param {{ single_match: boolean }[]} matchdays */
export function mixesMatchdayTypes(matchdays) {
	return matchdays.some((m) => m.single_match) && matchdays.some((m) => !m.single_match);
}

/** @param {import('./types.js').MatchdayTypes} days */
export function hasBothMatchdayTypes(days) {
	return days.winner_stays_on_matchdays > 0 && days.single_match_matchdays > 0;
}

const KEY = Symbol('peladex.matchdayType');

/** @type {import('./metrics.js').Unit[]} */
export const SINGLE_MATCH_UNITS = ['total', 'match'];

/** @param {() => import('./types.js').MatchdayTypes|null|undefined} getDays */
export function setMatchdayTypeContext(getDays) {
	setContext(KEY, {
		get single() {
			return getDays()?.matchday_type === 'single';
		}
	});
}

/** @returns {{ single: boolean }} */
export function getMatchdayTypeView() {
	return getContext(KEY) ?? { single: false };
}

/** @param {import('./metrics.js').Unit} unit @param {boolean} single */
export function visibleUnit(unit, single) {
	return single && unit === 'day' ? 'match' : unit;
}

export function matchdayTypeOptions() {
	return MATCHDAY_TYPES.map((id) => ({ id, label: t(`matchdayType.${id}`) }));
}
