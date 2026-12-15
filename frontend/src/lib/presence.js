/** @typedef {'any'|'quarter'|'third'|'half'} Presence */

/** @type {Record<Presence, [number, number]>} */
const SHARES = { any: [0, 1], quarter: [1, 4], third: [1, 3], half: [1, 2] };

/** @type {Presence[]} */
export const PRESENCES = ['any', 'quarter', 'third', 'half'];
/** @type {Presence} */
export const DEFAULT_PRESENCE = 'third';

/** @param {URLSearchParams} params @returns {Presence} */
export function presenceParam(params) {
	const value = /** @type {Presence} */ (params.get('presence'));
	return PRESENCES.includes(value) ? value : DEFAULT_PRESENCE;
}

/** @param {number} totalMatchdays @param {Presence} presence */
export function minimumMatchdays(totalMatchdays, presence) {
	const [numerator, denominator] = SHARES[presence];
	return Math.max(1, Math.ceil((totalMatchdays * numerator) / denominator));
}

/** @param {import('./types.js').PlayerRow[]} rows @param {number} minimum */
function requalify(rows, minimum) {
	return rows.map((row) => ({ ...row, qualified: row.matchdays >= minimum }));
}

/**
 * @param {import('./types.js').Stats} stats
 * @param {Presence} presence
 * @returns {import('./types.js').Stats}
 */
export function withPresence(stats, presence) {
	if (presence === DEFAULT_PRESENCE) return stats;
	const minimum = minimumMatchdays(stats.total_matchdays, presence);
	return {
		...stats,
		ranking: requalify(stats.ranking, minimum),
		previous_ranking: requalify(
			stats.previous_ranking,
			minimumMatchdays(stats.total_matchdays - 1, presence),
		),
		min_qualifying_matchdays: minimum
	};
}
