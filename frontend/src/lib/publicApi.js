import { browser } from '$app/environment';
import { statusMessage } from './http.js';
import { matchdayListQuery, matchdayListRequest } from './matchdayFeed.svelte.js';
import { matchdayTypeParam, matchdayTypeQuery } from './matchdayType.js';
import { t } from './i18n.svelte.js';
import { periodParam, periodQuery } from './period.js';

/**
 * @typedef {{ stats: import('./types.js').Stats, evolution: import('./types.js').Evolution }} PublicStats
 * @typedef {{
 *   name: string,
 *   description: string,
 *   mixed_days: boolean
 * }} PublicGroupSummary
 */

/** @type {Map<string, PublicStats>} */
const statsCache = new Map();
/** @type {Map<string, PublicGroupSummary>} */
const summaryCache = new Map();
let statsRoute = true;

/**
 * @param {typeof globalThis.fetch} fetch
 * @param {string} path
 * @returns {Promise<{ data: any, status: number }>}
 */
export async function fetchPublic(fetch, path) {
	try {
		const res = await fetch(`/api${path}`);
		if (!res.ok) return { data: null, status: res.status };
		return { data: await res.json(), status: 200 };
	} catch {
		return { data: null, status: 0 };
	}
}

/** @param {string|null} token */
export const tokenQuery = (token) => (token ? `t=${encodeURIComponent(token)}` : '');

/** @param {URLSearchParams} params */
export function statsFilterQuery(params) {
	return [matchdayTypeQuery(matchdayTypeParam(params)), periodQuery(periodParam(params))]
		.filter(Boolean)
		.join('&');
}

/** @param {string} slug @param {string|null} token @param {string} [filters] */
function publicPath(slug, token, filters = '') {
	const query = [tokenQuery(token), filters].filter(Boolean).join('&');
	return `/public/${encodeURIComponent(slug)}${query ? `?${query}` : ''}`;
}

/** @param {string} slug @param {string|null} token @param {string} [filters] */
const cacheKey = (slug, token, filters = '') => `${slug}|${token ?? ''}|${filters}`;

/** @param {import('./types.js').PublicGroup} group @returns {PublicGroupSummary} */
function summaryOf(group) {
	return {
		name: group.name,
		description: group.description,
		mixed_days: group.matchdays.mixed_types
	};
}

/**
 * Keeps what a full public response says for the rest of the visit, so a filter or a page that
 * comes back to it does not download it again. Only in the browser: on the server these maps
 * would be shared by every visitor.
 *
 * @param {string} slug @param {string|null} token @param {string} filters
 * @param {import('./types.js').PublicGroup} group
 */
export function rememberGroup(slug, token, filters, group) {
	if (!browser) return;
	const prefix = cacheKey(slug, token);
	for (const key of statsCache.keys()) if (key.startsWith(prefix)) statsCache.delete(key);
	summaryCache.set(prefix, summaryOf(group));
	statsCache.set(cacheKey(slug, token, filters), { stats: group.stats, evolution: group.evolution });
}

/**
 * The stats and evolution of `filters`, from the stats-only endpoint when the server has it and
 * from the full group otherwise (an older server answers the stats path with 404 or 405).
 *
 * @param {typeof globalThis.fetch} fetch
 * @param {string} slug @param {string|null} token @param {string} filters
 * @returns {Promise<{ data: PublicStats|null, status: number }>}
 */
export async function fetchPublicStats(fetch, slug, token, filters) {
	const key = cacheKey(slug, token, filters);
	const cached = statsCache.get(key);
	if (cached) return { data: cached, status: 200 };
	if (statsRoute) {
		const query = [tokenQuery(token), filters].filter(Boolean).join('&');
		const path = `/public/${encodeURIComponent(slug)}/stats${query ? `?${query}` : ''}`;
		const { data, status } = await fetchPublic(fetch, path);
		if (data) {
			const stats = { stats: data.stats, evolution: data.evolution };
			if (browser) statsCache.set(key, stats);
			return { data: stats, status };
		}
		if (status !== 404 && status !== 405) return { data: null, status };
	}
	const { data, status } = await fetchPublic(fetch, publicPath(slug, token, filters));
	if (!data) return { data: null, status };
	statsRoute = false;
	rememberGroup(slug, token, filters, data);
	return { data: { stats: data.stats, evolution: data.evolution }, status };
}

/**
 * What the player page needs from the group: its summary once per visit, and the stats and
 * evolution of the current filters. A visitor arriving from the group page already has them all.
 *
 * @param {typeof globalThis.fetch} fetch
 * @param {string} slug @param {string|null} token @param {string} filters
 * @returns {Promise<{
 *   group: PublicGroupSummary|null,
 *   stats: import('./types.js').Stats|null,
 *   evolution: import('./types.js').Evolution|null,
 *   status: number
 * }>}
 */
export async function loadGroupContext(fetch, slug, token, filters) {
	const summary = summaryCache.get(cacheKey(slug, token));
	if (summary) {
		const { data, status } = await fetchPublicStats(fetch, slug, token, filters);
		return {
			group: data ? summary : null,
			stats: data?.stats ?? null,
			evolution: data?.evolution ?? null,
			status
		};
	}
	const { data, status } = await fetchPublic(fetch, publicPath(slug, token, filters));
	if (!data) return { group: null, stats: null, evolution: null, status };
	rememberGroup(slug, token, filters, data);
	return { group: summaryOf(data), stats: data.stats, evolution: data.evolution, status };
}

/**
 * The group with its first page of matchdays, read once per page visit. The filters are read
 * untracked, so changing them does not run this again: the page fetches what the new filters need,
 * the stats and, on the matchdays tab, the matching page of days through the matchday feed.
 *
 * @param {import('@sveltejs/kit').LoadEvent<{ slug?: string }>} event
 */
export async function loadPublicGroup({ fetch, params, url, untrack }) {
	const slug = params.slug ?? '';
	const token = url.searchParams.get('t');
	const [filters, listRequest] = untrack(() => [
		statsFilterQuery(url.searchParams),
		matchdayListRequest(url.searchParams)
	]);
	const path = publicPath(slug, token, matchdayListQuery(listRequest));
	const { data, status } = await fetchPublic(fetch, path);
	if (data) rememberGroup(slug, token, filters, data);
	return {
		group: /** @type {import('./types.js').PublicGroup|null} */ (data),
		status,
		filters,
		listRequest
	};
}

/** @param {number} status */
export function publicErrorMessage(status) {
	if (status === 200) return '';
	if (status === 403 || status === 404 || status === 422) return t('public.unavailable');
	if (status === 0) return t('error.body');
	return statusMessage(status);
}
