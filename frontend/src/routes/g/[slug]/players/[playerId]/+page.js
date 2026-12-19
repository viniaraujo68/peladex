import { error } from '@sveltejs/kit';
import { clampMinMatchdays } from '$lib/components/MinMatchdaysField.svelte';
import { fetchPublic, loadGroupContext, statsFilterQuery, tokenQuery } from '$lib/publicApi.js';

export const ssr = true;

const DEFAULT_MIN_MATCHDAYS = 3;

/** @type {import('./$types').PageLoad} */
export async function load({ fetch, params, url }) {
	if (!/^[1-9]\d{0,9}$/.test(params.playerId)) error(404, 'No such player in this public group.');
	const token = url.searchParams.get('t');
	const slug = params.slug;
	const minMatchdays = clampMinMatchdays(url.searchParams.get('min'), DEFAULT_MIN_MATCHDAYS);
	const filters = statsFilterQuery(url.searchParams);
	const detailQuery = [tokenQuery(token), filters, `min_matchdays=${minMatchdays}`]
		.filter(Boolean)
		.join('&');

	const [detail, context] = await Promise.all([
		fetchPublic(
			fetch,
			`/public/${encodeURIComponent(slug)}/players/${params.playerId}?${detailQuery}`
		),
		loadGroupContext(fetch, slug, token, filters)
	]);

	if (detail.status === 404 && context.status === 200) {
		error(404, 'No such player in this public group.');
	}

	return {
		detail: detail.data,
		group: context.group,
		stats: context.stats,
		evolution: context.evolution,
		status: detail.status === 200 ? context.status : detail.status,
		minMatchdays
	};
}
