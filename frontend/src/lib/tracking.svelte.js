import { getContext, setContext } from 'svelte';
import { t } from './i18n.svelte.js';

const KEY = Symbol('peladex.tracking');

/** @typedef {{ trackScorers: boolean, trackAssists: boolean }} Tracking */
/** @typedef {import('./types.js').TrackingLevel} TrackingLevel */

/** @type {Tracking} */
const DEFAULT = { trackScorers: true, trackAssists: false };

/** @type {TrackingLevel[]} */
export const TRACKING_LEVELS = ['score', 'scorers', 'assists'];

export function trackingLevelOptions() {
	return TRACKING_LEVELS.map((id) => ({ id, label: t(`tracking.${id}`) }));
}

/** @returns {Tracking} */
export function getTracking() {
	return getContext(KEY) ?? DEFAULT;
}

/**
 * @param {() => import('./types.js').TrackingCoverage|null|undefined} getCoverage
 * @returns {Tracking}
 */
export function setCoverageTracking(getCoverage) {
	const tracking = {
		get trackScorers() {
			const coverage = getCoverage();
			return coverage ? coverage.scorer_matchdays > 0 : DEFAULT.trackScorers;
		},
		get trackAssists() {
			const coverage = getCoverage();
			return coverage ? coverage.assist_matchdays > 0 : DEFAULT.trackAssists;
		}
	};
	setContext(KEY, tracking);
	return tracking;
}
