/** @typedef {[number, number]} Share */

/** @type {Share} */
export const DEFAULT_SHARE = [1, 3];
/** @type {Share} */
const NO_MINIMUM = [0, 1];
const MAX_DENOMINATOR = 1000;

/** @param {number} a @param {number} b @returns {number} */
const gcd = (a, b) => (b === 0 ? a : gcd(b, a % b));

/** @param {Share} share */
export function isDefaultShare([numerator, denominator]) {
	return numerator === DEFAULT_SHARE[0] && denominator === DEFAULT_SHARE[1];
}

/** @param {URLSearchParams} params @returns {Share} */
export function presenceParam(params) {
	const value = params.get('presence');
	if (value === '0') return NO_MINIMUM;
	const match = /^(\d{1,4})\/(\d{1,4})$/.exec(value ?? '');
	if (!match) return DEFAULT_SHARE;
	const numerator = Number(match[1]);
	const denominator = Number(match[2]);
	if (numerator < 1 || numerator > denominator || denominator > MAX_DENOMINATOR) return DEFAULT_SHARE;
	const divisor = gcd(numerator, denominator);
	return [numerator / divisor, denominator / divisor];
}

/** @param {Share} share */
export function presenceUpdate(share) {
	if (isDefaultShare(share)) return null;
	return share[0] === 0 ? '0' : `${share[0]}/${share[1]}`;
}

/** @param {number} totalMatchdays @param {Share} share */
export function minimumMatchdays(totalMatchdays, [numerator, denominator]) {
	return Math.max(1, Math.ceil((totalMatchdays * numerator) / denominator));
}

/**
 * The simplest share whose minimum over `totalMatchdays` is `minimum`, so 3 of 9 reads as a third
 * and keeps meaning a third when the period changes.
 *
 * @param {number} minimum
 * @param {number} totalMatchdays
 * @returns {Share}
 */
export function shareFor(minimum, totalMatchdays) {
	if (minimum <= 1) return NO_MINIMUM;
	for (let denominator = 1; ; denominator++) {
		const numerator = Math.floor((denominator * (minimum - 1)) / totalMatchdays) + 1;
		if (numerator * totalMatchdays <= minimum * denominator) return [numerator, denominator];
	}
}

/** @param {import('./types.js').TrackingCoverage} coverage @param {Share} share */
function requalifiedCoverage(coverage, share) {
	return {
		...coverage,
		min_qualifying_scorer_matchdays: minimumMatchdays(coverage.scorer_matchdays, share),
		min_qualifying_assist_matchdays: minimumMatchdays(coverage.assist_matchdays, share)
	};
}

/**
 * @param {import('./types.js').PlayerRow[]} rows
 * @param {number} minimum
 * @param {import('./types.js').TrackingCoverage} coverage
 */
function requalify(rows, minimum, coverage) {
	return rows.map((row) => ({
		...row,
		qualified: row.matchdays >= minimum,
		scorer_qualified: row.scorer_matchdays >= coverage.min_qualifying_scorer_matchdays,
		assist_qualified: row.assist_matchdays >= coverage.min_qualifying_assist_matchdays
	}));
}

/** @typedef {import('./types.js').Stats & { previous_min_qualifying_matchdays: number }} RankedStats */

/**
 * @param {import('./types.js').Stats} stats
 * @param {Share} share
 * @returns {RankedStats}
 */
export function withPresence(stats, share) {
	const previousMinimum = minimumMatchdays(stats.total_matchdays - 1, share);
	if (isDefaultShare(share)) return { ...stats, previous_min_qualifying_matchdays: previousMinimum };
	const minimum = minimumMatchdays(stats.total_matchdays, share);
	const coverage = requalifiedCoverage(stats.coverage, share);
	const previousCoverage = requalifiedCoverage(stats.previous_coverage, share);
	return {
		...stats,
		coverage,
		previous_coverage: previousCoverage,
		ranking: requalify(stats.ranking, minimum, coverage),
		previous_ranking: requalify(stats.previous_ranking, previousMinimum, previousCoverage),
		min_qualifying_matchdays: minimum,
		previous_min_qualifying_matchdays: previousMinimum
	};
}

/**
 * @param {import('./types.js').PlayerRow[]} rows
 * @param {number} playerId
 */
export function winRateRank(rows, playerId) {
	const ranked = rows.filter((row) => row.qualified && row.win_rate !== null);
	const own = ranked.find((row) => row.player_id === playerId);
	if (!own) return null;
	const rate = /** @type {number} */ (own.win_rate);
	return 1 + ranked.filter((row) => /** @type {number} */ (row.win_rate) > rate).length;
}
