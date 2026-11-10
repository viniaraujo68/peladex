import { t } from './i18n.svelte.js';

/** @typedef {'matchdays'|'ranking'|'players'|'combos'|'stats'} PublicTabId */
/** @typedef {PublicTabId|'settings'} OwnerTabId */

/** @type {PublicTabId[]} */
export const PUBLIC_TAB_IDS = ['matchdays', 'ranking', 'players', 'combos', 'stats'];
/** @type {OwnerTabId[]} */
export const OWNER_TAB_IDS = [...PUBLIC_TAB_IDS, 'settings'];
export const DEFAULT_TAB = PUBLIC_TAB_IDS[0];

/** @param {string[]} ids */
const labelled = (ids) => ids.map((id) => ({ id, label: t(`tab.${id}`) }));

export function publicTabs() {
	return labelled(PUBLIC_TAB_IDS);
}

export function ownerTabs() {
	return labelled(OWNER_TAB_IDS);
}
