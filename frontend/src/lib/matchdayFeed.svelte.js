import { page } from '$app/state';
import { readIdListParam } from './groupView.svelte.js';
import { get, errorMessage } from './http.js';
import { viewFilterQuery } from './period.js';

/** @typedef {import('./types.js').MatchdayPage} MatchdayPage */
/** @typedef {{ query: string, page: MatchdayPage }} FirstPage */

export const DEFAULT_PAGE_SIZE = 10;
export const MAX_PAGE_SIZE = 100;

/** @param {URLSearchParams} params */
export function venueParam(params) {
	return readIdListParam(params, 'venue').slice(0, 1);
}

/** @param {URLSearchParams} params */
export function matchdayListQuery(params) {
	return [
		viewFilterQuery(params),
		...venueParam(params).map((id) => `venue_id=${id}`),
		...readIdListParam(params, 'players').map((id) => `player_id=${id}`)
	]
		.filter(Boolean)
		.join('&');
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
		/** @type {{ seed: MatchdayPage, query: string, page: MatchdayPage, items: import('./types.js').Matchday[] }|null} */ (
			null
		)
	);
	let loading = $state(false);
	let loadingMore = $state(false);
	let error = $state('');
	let attempt = $state(0);

	const query = $derived(matchdayListQuery(page.url.searchParams));
	const seed = $derived(first());
	const shown = $derived.by(() => {
		if (!seed) return null;
		if (fetched?.seed === seed.page) return fetched;
		return { seed: seed.page, query: seed.query, page: seed.page, items: seed.page.items };
	});

	/**
	 * @param {string} listQuery
	 * @param {string} [before]
	 */
	const pageUrl = (listQuery, before) => {
		const search = [access(), listQuery, before ? `before=${before}` : '']
			.filter(Boolean)
			.join('&');
		return `${path()}${search ? `?${search}` : ''}`;
	};

	$effect(() => {
		attempt;
		const wanted = query;
		const from = seed?.page;
		if (!from || !active()) return;
		if (shown?.query === wanted) {
			error = '';
			return;
		}
		let current = true;
		loading = true;
		error = '';
		get(pageUrl(wanted))
			.then((loaded) => {
				if (current) fetched = { seed: from, query: wanted, page: loaded, items: loaded.items };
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

	async function loadMore() {
		const from = shown;
		if (!from?.page.next_before || loadingMore) return;
		loadingMore = true;
		error = '';
		try {
			const more = await get(pageUrl(from.query, from.page.next_before));
			if (shown === from) {
				fetched = { ...from, page: more, items: [...from.items, ...more.items] };
			}
		} catch (e) {
			if (shown === from) error = errorMessage(e);
		} finally {
			loadingMore = false;
		}
	}

	return {
		get items() {
			return shown?.items ?? [];
		},
		get total() {
			return shown?.page.total ?? 0;
		},
		get matching() {
			return shown?.page.matching ?? 0;
		},
		get mismatchCount() {
			return shown?.page.mismatch_count ?? 0;
		},
		get mixedTypes() {
			return shown?.page.mixed_types ?? false;
		},
		get hasMore() {
			return Boolean(shown?.page.next_before);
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
		get loadingMore() {
			return loadingMore;
		},
		get error() {
			return error;
		},
		retry() {
			error = '';
			if (shown?.query === query) return loadMore();
			attempt += 1;
		},
		loadMore
	};
}

/** @typedef {ReturnType<typeof createMatchdayFeed>} MatchdayFeed */
