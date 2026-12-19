import { tick } from 'svelte';
import { goto } from '$app/navigation';
import { page } from '$app/state';
import { withSearchParams } from '@viniaraujo68/plinth/routing';
import {
	filterFromParams,
	filterToParams,
	sortFromParams,
	sortToParams
} from '@viniaraujo68/plinth/table';
import { parseUnit } from './metrics.js';
import { presenceParam } from './presence.js';
import { revealPanelStart, scrollParent } from './scroll.js';

/** @type {import('@viniaraujo68/plinth/table').SortState} */
export const DEFAULT_SORT = { key: 'win_rate', direction: 'desc' };

/** @param {Record<string, string|null>} updates */
export function replaceParams(updates) {
	return goto(withSearchParams(page.url, updates), {
		keepFocus: true,
		noScroll: true,
		replaceState: true
	});
}

/** @param {string} href @param {string} query */
export function withQuery(href, query) {
	if (!query) return href;
	return `${href}${href.includes('?') ? '&' : '?'}${query}`;
}

/** @param {URLSearchParams} params @param {string} key */
export function readIdListParam(params, key) {
	const ids = (params.get(key) ?? '')
		.split(',')
		.map(Number)
		.filter((value) => Number.isInteger(value) && value > 0);
	return [...new Set(ids)];
}

/** @param {{ a: number[], b: number[] }} sides */
export function sidesParams(sides) {
	return {
		a: sides.a.length ? sides.a.join(',') : null,
		b: sides.b.length ? sides.b.join(',') : null
	};
}

/**
 * @template {string} Tab
 * @param {{ tabIds: Tab[], defaultTab: Tab }} options
 */
export function createGroupView({ tabIds, defaultTab }) {
	let panel = $state(/** @type {HTMLElement|undefined} */ (undefined));
	let boardScroll = 0;

	const params = () => page.url.searchParams;

	const view = {
		get tab() {
			const requested = /** @type {Tab|null} */ (params().get('tab'));
			return requested && tabIds.includes(requested) ? requested : defaultTab;
		},
		get unit() {
			return parseUnit(params().get('per'));
		},
		get presence() {
			return presenceParam(params());
		},
		get sort() {
			return sortFromParams(params(), DEFAULT_SORT);
		},
		get focus() {
			return /** @type {import('./metrics.js').MetricId|null} */ (params().get('focus'));
		},
		get section() {
			return params().get('section');
		},
		get line() {
			return params().get('line');
		},
		get panel() {
			return panel;
		},
		set panel(element) {
			panel = element;
		},
		/** @param {string} id */
		tabHref(id) {
			const url = withSearchParams(page.url, { tab: id === defaultTab ? null : id });
			return `${url.pathname}${url.search}`;
		},
		/** @param {string} id */
		setTab(id) {
			if (id === view.tab) return;
			goto(view.tabHref(id), { keepFocus: true, noScroll: true });
		},
		/** @param {string|null} id */
		setSection(id) {
			return goto(withSearchParams(page.url, { section: id, focus: null }), {
				keepFocus: true,
				noScroll: true
			});
		},
		/** @param {string|null} line */
		setLine(line) {
			return replaceParams({ line });
		},
		/** @param {import('@viniaraujo68/plinth/table').SortState} sort */
		setSort(sort) {
			return replaceParams(sortToParams(sort, DEFAULT_SORT));
		},
		/**
		 * The ranking's filters as the URL holds them, read against `columns` so a rule on a column
		 * this group does not show (assists, in a group that does not track them) is dropped.
		 *
		 * @template T
		 * @param {import('@viniaraujo68/plinth/table').Column<T>[]} columns
		 */
		filtersFor(columns) {
			return filterFromParams(params(), columns);
		},
		/**
		 * Writes the filters to the URL, through a navigation like every other param here: a shallow
		 * `replaceState` would leave `page.url` behind, and the next tab or sort change, built from
		 * it, would drop the filters again. Only the URL follows — the table keeps its own copy,
		 * which can hold what the URL cannot, like a group with nothing in it yet.
		 *
		 * @param {import('@viniaraujo68/plinth/table').FilterGroup} filters
		 */
		setFilters(filters) {
			const updates = filterToParams(filters);
			if (withSearchParams(page.url, updates).search === page.url.search) return;
			return replaceParams(updates);
		},
		/**
		 * Opening a focus pushes a history entry, so the browser's back returns to the boards; closing
		 * one that was pushed goes back through that entry instead of stacking another.
		 *
		 * @param {string|null} value
		 * @param {{ section?: string|null }} [landing]
		 */
		async setFocus(value, landing = {}) {
			const scroller = panel ? scrollParent(panel) : null;
			const opening = value !== null && !view.focus;
			const pushed = /** @type {{ focusPushed?: boolean }} */ (page.state).focusPushed === true;
			if (value === null && pushed) {
				history.back();
				return;
			}
			if (opening && scroller) boardScroll = scroller.scrollTop;
			await goto(withSearchParams(page.url, { ...(value === null ? landing : {}), focus: value }), {
				keepFocus: true,
				noScroll: true,
				replaceState: !opening,
				state: opening ? { focusPushed: true } : page.state
			});
			await tick();
			if (!panel || !scroller) return;
			if (opening) revealPanelStart(panel);
			else if (!value) scroller.scrollTop = boardScroll;
		}
	};
	return view;
}
