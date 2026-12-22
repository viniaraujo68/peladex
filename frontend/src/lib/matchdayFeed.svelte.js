import { page } from '$app/state';
import { readIdListParam, replaceParams, withQuery } from './groupView.svelte.js';
import { get, errorMessage } from './http.js';
import { viewFilterQuery } from './period.js';

/** @typedef {import('./types.js').MatchdayPage} MatchdayPage */
/** @typedef {{ filters: string, number: number }} ListRequest */
/** @typedef {{ request: ListRequest, page: MatchdayPage }} FirstPage */

const MAX_ID = 2 ** 31 - 1;
const MAX_PLAYER_FILTERS = 40;

/** @param {URLSearchParams} params @param {string} key */
const idsParam = (params, key) => readIdListParam(params, key).filter((id) => id <= MAX_ID);

/** @param {URLSearchParams} params */
export function venueParam(params) {
	return idsParam(params, 'venue').slice(0, 1);
}

/** @param {URLSearchParams} params */
export function playersParam(params) {
	return idsParam(params, 'players').slice(0, MAX_PLAYER_FILTERS);
}

/** @param {URLSearchParams} params */
function pageNumberParam(params) {
	const number = Number(params.get('page'));
	return Number.isInteger(number) && number > 1 ? Math.min(number, MAX_ID) : 1;
}

/** @param {number} number */
export const pageUpdate = (number) => ({ page: number > 1 ? String(number) : null });

/** @param {URLSearchParams} params */
function matchdayFilterQuery(params) {
	return [
		viewFilterQuery(params),
		...venueParam(params).map((id) => `venue_id=${id}`),
		...playersParam(params).map((id) => `player_id=${id}`)
	]
		.filter(Boolean)
		.join('&');
}

/** @param {URLSearchParams} params @returns {ListRequest} */
export function matchdayListRequest(params) {
	return { filters: matchdayFilterQuery(params), number: pageNumberParam(params) };
}

/** @param {ListRequest} request */
export function matchdayListQuery({ filters, number }) {
	return [filters, number > 1 ? `page=${number}` : ''].filter(Boolean).join('&');
}

/**
 * @param {{
 *   path: () => string,
 *   first: () => FirstPage|null,
 *   active: () => boolean
 * }} options
 */
export function createMatchdayFeed({ path, first, active }) {
	let fetched = $state.raw(/** @type {(FirstPage & { seed: MatchdayPage })|null} */ (null));
	let loading = $state(false);
	let error = $state('');
	let attempt = $state(0);

	const filters = $derived(matchdayFilterQuery(page.url.searchParams));
	const number = $derived(pageNumberParam(page.url.searchParams));
	const seed = $derived(first());
	const shown = $derived.by(() => {
		if (!seed) return null;
		if (fetched?.seed === seed.page) return fetched;
		return { seed: seed.page, request: seed.request, page: seed.page };
	});
	const settled = $derived(
		!!shown &&
			shown.request.filters === filters &&
			(shown.request.number === number || shown.page.page === number)
	);

	$effect(() => {
		attempt;
		const request = { filters, number };
		const from = seed?.page;
		if (!from || !shown || !active()) return;
		if (settled) {
			error = '';
			if (shown.page.page !== number) replaceParams(pageUpdate(shown.page.page));
			return;
		}
		let current = true;
		loading = true;
		error = '';
		get(withQuery(path(), matchdayListQuery(request)))
			.then((loaded) => {
				if (current) fetched = { seed: from, request, page: loaded };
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
			return shown
				? matchdayListQuery({ filters: shown.request.filters, number: shown.page.page })
				: '';
		},
		get stale() {
			return !settled;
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
