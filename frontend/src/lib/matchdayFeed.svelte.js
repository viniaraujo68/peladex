import { page } from '$app/state';
import { readIdListParam, replaceParams } from './groupView.svelte.js';
import { get, errorMessage } from './http.js';
import { viewFilterQuery } from './period.js';

/** @typedef {import('./types.js').MatchdayPage} MatchdayPage */
/** @typedef {{ query: string, page: MatchdayPage }} FirstPage */

/** @param {URLSearchParams} params */
export function venueParam(params) {
	return readIdListParam(params, 'venue').slice(0, 1);
}

/** @param {URLSearchParams} params */
export function pageParam(params) {
	const number = Number(params.get('page'));
	return Number.isInteger(number) && number > 1 ? number : 1;
}

/** @param {number} number */
export const pageUpdate = (number) => ({ page: number > 1 ? String(number) : null });

/** @param {URLSearchParams} params */
function matchdayFilterQuery(params) {
	return [
		viewFilterQuery(params),
		...venueParam(params).map((id) => `venue_id=${id}`),
		...readIdListParam(params, 'players').map((id) => `player_id=${id}`)
	]
		.filter(Boolean)
		.join('&');
}

/** @param {string} filters @param {number} number */
const numbered = (filters, number) =>
	[filters, number > 1 ? `page=${number}` : ''].filter(Boolean).join('&');

/** @param {string} query */
const filtersOf = (query) => query.replace(/&?page=\d+$/, '');

/** @param {URLSearchParams} params */
export function matchdayListQuery(params) {
	return numbered(matchdayFilterQuery(params), pageParam(params));
}

/**
 * @param {{
 *   path: () => string,
 *   access?: () => string,
 *   first: () => FirstPage|null,
 *   active: () => boolean
 * }} options
 */
export function createMatchdayFeed({ path, access = () => '', first, active }) {
	let fetched = $state.raw(
		/** @type {{ seed: MatchdayPage, query: string, page: MatchdayPage }|null} */ (null)
	);
	let loading = $state(false);
	let error = $state('');
	let attempt = $state(0);

	const query = $derived(matchdayListQuery(page.url.searchParams));
	const seed = $derived(first());
	const shown = $derived.by(() => {
		if (!seed) return null;
		if (fetched?.seed === seed.page) return fetched;
		return { seed: seed.page, query: seed.query, page: seed.page };
	});

	$effect(() => {
		attempt;
		const wanted = query;
		const from = seed?.page;
		if (!from || !shown || !active()) return;
		const wantedPage = pageParam(page.url.searchParams);
		if (shown.query === wanted) {
			error = '';
			if (shown.page.page !== wantedPage) replaceParams(pageUpdate(shown.page.page));
			return;
		}
		if (wantedPage > 1 && filtersOf(shown.query) !== filtersOf(wanted)) {
			replaceParams(pageUpdate(1));
			return;
		}
		let current = true;
		loading = true;
		error = '';
		const search = [access(), wanted].filter(Boolean).join('&');
		get(`${path()}${search ? `?${search}` : ''}`)
			.then((loaded) => {
				if (!current) return;
				fetched = { seed: from, query: numbered(filtersOf(wanted), loaded.page), page: loaded };
			})
			.catch((e) => {
				if (current) error = errorMessage(e);
			})
			.finally(() => {
				if (current) loading = false;
			});
		return () => {
			current = false;
			loading = false;
		};
	});

	return {
		get items() {
			return shown?.page.items ?? [];
		},
		get total() {
			return shown?.page.total ?? 0;
		},
		get matching() {
			return shown?.page.matching ?? 0;
		},
		get page() {
			return shown?.page.page ?? 1;
		},
		get pages() {
			return shown?.page.pages ?? 1;
		},
		get mismatchCount() {
			return shown?.page.mismatch_count ?? 0;
		},
		get mixedTypes() {
			return shown?.page.mixed_types ?? false;
		},
		get shownQuery() {
			return shown?.query ?? '';
		},
		get stale() {
			return shown?.query !== query;
		},
		get loading() {
			return loading;
		},
		get error() {
			return error;
		},
		retry() {
			attempt += 1;
		}
	};
}

/** @typedef {ReturnType<typeof createMatchdayFeed>} MatchdayFeed */
