import { error } from '@sveltejs/kit';
import { viewFilterQuery } from '$lib/period.js';
import { fetchPublic } from '$lib/publicApi.js';

export const ssr = true;

/** @type {import('./$types').PageLoad} */
export async function load({ fetch, params, url }) {
	const token = url.searchParams.get('t');
	const tokenQuery = token ? `t=${encodeURIComponent(token)}` : '';
	const slug = encodeURIComponent(params.slug);
	const minMatchdays = url.searchParams.get('min') ?? '3';
	const filterQuery = [tokenQuery, viewFilterQuery(url.searchParams)].filter(Boolean).join('&');

	const detailQuery = [filterQuery, `min_matchdays=${encodeURIComponent(minMatchdays)}`]
		.filter(Boolean)
		.join('&');

	const [detail, group] = await Promise.all([
		fetchPublic(fetch, `/public/${slug}/players/${params.playerId}?${detailQuery}`),
		fetchPublic(fetch, `/public/${slug}${filterQuery ? `?${filterQuery}` : ''}`)
	]);

	if (detail.status === 404) error(404, 'No such player in this public group.');

	return {
		detail: detail.data,
		group: group.data,
		status: detail.status === 200 ? group.status : detail.status,
		minMatchdays: Number(minMatchdays) || 3
	};
}
