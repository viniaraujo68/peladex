import { t } from './i18n.svelte.js';
import { METRICS } from './metrics.js';

/** @typedef {'matchdays'|'ranking'|'players'|'combos'|'stats'} PublicTabId */
/** @typedef {PublicTabId|'settings'} OwnerTabId */

/** @type {PublicTabId[]} */
export const PUBLIC_TAB_IDS = ['matchdays', 'ranking', 'players', 'combos', 'stats'];
/** @type {OwnerTabId[]} */
export const OWNER_TAB_IDS = [...PUBLIC_TAB_IDS, 'settings'];
export const DEFAULT_TAB = PUBLIC_TAB_IDS[0];

/** @type {string[]} */
const FILTERED_TABS = ['ranking', 'players', 'combos', 'stats'];

/** @param {string} tab */
export function hasViewFilters(tab) {
	return FILTERED_TABS.includes(tab);
}

/** @param {string} tab @param {boolean} trackScorers @param {string|null} focus */
export function hasUnitFilter(tab, trackScorers, focus) {
	if (tab === 'ranking') return true;
	if (tab !== 'players' || !trackScorers) return false;
	if (!focus) return true;
	const metric = METRICS.find((m) => m.id === focus);
	return Boolean(metric?.perUnit && !metric.fixedUnit);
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
