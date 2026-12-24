<script>
	import { publicErrorMessage } from '$lib/publicApi.js';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { revealActiveTab } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import ViewFilters from '$lib/components/ViewFilters.svelte';
	import PlayerProfile from '$lib/components/PlayerProfile.svelte';
	import PlayerTitle from '$lib/components/PlayerTitle.svelte';
	import { Tabs } from '@viniaraujo68/plinth/components';
	import { publicTabs } from '$lib/groupTabs.js';
	import { setMatchdayTypeContext } from '$lib/matchdayType.js';
	import { viewFilterQuery, viewLinkQuery } from '$lib/period.js';
	import { publicPhotoUrl } from '$lib/photo.js';

	/**
	 * @type {{ data: {
	 *   detail: import('$lib/types.js').PlayerDetail|null,
	 *   group: import('$lib/publicApi.js').PublicGroupSummary|null,
	 *   stats: import('$lib/types.js').Stats|null,
	 *   evolution: import('$lib/types.js').Evolution|null,
	 *   status: number,
	 *   minMatchdays: number
	 * } }}
	 */
	let { data } = $props();

	const detail = $derived(data.detail);
	const group = $derived(data.group);

	setMatchdayTypeContext(() => detail?.matchday_types);
	const token = $derived(page.url.searchParams.get('t'));
	const slug = $derived(/** @type {string} */ (page.params.slug));

	const error = $derived(publicErrorMessage(data.status));

	const tokenQuery = $derived(token ? `t=${encodeURIComponent(token)}` : '');
	const viewQuery = $derived(viewFilterQuery(page.url.searchParams));
	const filterQuery = $derived(
		[tokenQuery, viewLinkQuery(page.url.searchParams)].filter(Boolean).join('&')
	);

	/** @param {number} playerId */
	const playerHref = (playerId) =>
		`/g/${slug}/players/${playerId}${filterQuery ? `?${filterQuery}` : ''}`;

	/** @param {string} tab */
	const tabHref = (tab) => `/g/${slug}?${[`tab=${tab}`, filterQuery].filter(Boolean).join('&')}`;

	/** @param {string} board */
	const boardHref = (board) => `${tabHref('players')}&focus=${board}`;

	/** @param {number} value */
	function setMinMatchdays(value) {
		const url = new URL(page.url);
		url.searchParams.set('min', String(value));
		goto(url, { keepFocus: true, noScroll: true });
	}

	const title = $derived(detail ? t('title.player', { name: detail.name }) : t('title.home'));
</script>

<svelte:head>
	<title>{title}</title>
	{#if detail && group}
		<meta
			name="description"
			content={`${detail.name}, ${group.name}. ${t('public.metaTagline')}`}
		/>
		<meta property="og:type" content="profile" />
		<meta property="og:site_name" content="Peladex" />
		<meta property="og:title" content={title} />
		<meta property="og:url" content={page.url.origin + page.url.pathname} />
	{/if}
	<meta name="robots" content="noindex" />
</svelte:head>

{#if error}
	<div class="card mx-auto max-w-(--form-width) items-center gap-4 bg-base-100 px-5 py-12 text-center">
		<p class="text-base-content/65">{error}</p>
		<a href="/" class="btn">{t('error.home')}</a>
	</div>
{:else if detail && group && data.stats && data.evolution}
	<a href={tabHref('players')} class="mb-2 inline-block text-sm text-base-content/80 hover:text-base-content">
		← {group.name}
	</a>
	<div {@attach revealActiveTab('players')}>
		<Tabs
			tabs={publicTabs().map((tab) => ({ ...tab, href: tabHref(tab.id) }))}
			value="players"
			onchange={(tab) => goto(tabHref(tab))}
			label={t('tab.sections')}
			controls="public-panel"
			idPrefix="ptab"
			center
			class="mb-6"
		/>
	</div>
	<ViewFilters
		days={detail.matchday_types}
		mixedDays={group.mixed_days}
		presenceStats={data.stats ?? undefined}
	/>
	<div id="public-panel" role="tabpanel" aria-labelledby="ptab-players">
		<PlayerTitle
			name={detail.name}
			summary={detail.summary}
			stats={data.stats}
			age={detail.age}
			positions={detail.positions}
			photoUrl={publicPhotoUrl(slug, detail.player_id, detail.photo_version, token)}
		/>
		{#key viewQuery}
			<PlayerProfile
				{detail}
				stats={data.stats}
				evolution={data.evolution}
				{boardHref}
				minMatchdays={data.minMatchdays}
				onMinMatchdays={setMinMatchdays}
				{playerHref}
			/>
		{/key}
	</div>
{/if}
