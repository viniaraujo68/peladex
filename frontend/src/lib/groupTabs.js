import { t } from './i18n.svelte.js';

/** @typedef {'matchdays'|'ranking'|'players'|'combos'|'stats'} PublicTabId */
/** @typedef {PublicTabId|'settings'} OwnerTabId */

/** @type {PublicTabId[]} */
export const PUBLIC_TAB_IDS = ['matchdays', 'ranking', 'players', 'combos', 'stats'];
/** @type {OwnerTabId[]} */
export const OWNER_TAB_IDS = [...PUBLIC_TAB_IDS, 'settings'];
export const DEFAULT_TAB = PUBLIC_TAB_IDS[0];

/** @type {string[]} */
const FILTERED_TABS = ['matchdays', 'ranking', 'players', 'combos', 'stats'];

/** @param {string} tab */
export function hasViewFilters(tab) {
	return FILTERED_TABS.includes(tab);
}

/** @param {string} tab @returns {import('./types.js').MatchdayType|null} */
export function tabDefaultMatchdayType(tab) {
	return tab === 'matchdays' ? 'all' : null;
}

/** @param {string} tab @param {boolean} trackScorers */
export function hasUnitFilter(tab, trackScorers) {
	return tab === 'ranking' || (tab === 'players' && trackScorers);
}

/** @param {string} tab */
export function hasPresenceFilter(tab) {
	return tab === 'ranking' || tab === 'players';
}

/** @param {string} tab @param {boolean} trackAssists */
export function unitFilterTitle(tab, trackAssists) {
	if (tab !== 'players') return undefined;
	return t(trackAssists ? 'unit.scopeBoth' : 'unit.scopeGoals');
}

/** @param {string[]} ids */
const labelled = (ids) => ids.map((id) => ({ id, label: t(`tab.${id}`) }));

export function publicTabs() {
	return labelled(PUBLIC_TAB_IDS);
}

export function ownerTabs() {
	return labelled(OWNER_TAB_IDS);
}
