<script>
	import { untrack } from 'svelte';
	import { periodParam, viewFilterQuery, viewLinkQuery } from '$lib/period.js';
	import {
		fetchPublicStats,
		publicErrorMessage,
		rememberGroup,
		statsFilterQuery
	} from '$lib/publicApi.js';
	import { publicPhotoUrl } from '$lib/photo.js';
	import { page } from '$app/state';
	import { get, statusMessage } from '$lib/http.js';
	import { revealActiveTab } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import { setCoverageTracking } from '$lib/tracking.svelte.js';
	import GroupAnalysisPanel from '$lib/components/GroupAnalysisPanel.svelte';
	import MatchdaysList from '$lib/components/MatchdaysList.svelte';
	import { Tabs } from '@viniaraujo68/plinth/components';
	import PublicGroupHeader from '$lib/components/PublicGroupHeader.svelte';
	import {
		DEFAULT_TAB,
		PUBLIC_TAB_IDS,
		hasPresenceFilter,
		hasUnitFilter,
		hasViewFilters,
		tabDefaultMatchdayType,
		publicTabs
	} from '$lib/groupTabs.js';
	import ViewFilters from '$lib/components/ViewFilters.svelte';
	import { matchdayTypeParam, setMatchdayTypeContext } from '$lib/matchdayType.js';
	import { createMatchdayFeed } from '$lib/matchdayFeed.svelte.js';
	import { createGroupView, replaceParams, withQuery } from '$lib/groupView.svelte.js';

	/**
	 * @type {{ data: {
	 *   group: import('$lib/types.js').PublicGroup|null,
	 *   status: number,
	 *   filters: string,
	 *   listRequest: import('$lib/matchdayFeed.svelte.js').ListRequest
	 * } }}
	 */
	let { data } = $props();

	/** @typedef {import('$lib/publicApi.js').PublicStats & { filters: string }} LoadedStats */

	const STATS_PARAMS = ['matchday_type', 'date_from', 'date_to'];

	const token = $derived(page.url.searchParams.get('t'));
	const slug = $derived(/** @type {string} */ (page.params.slug));

	const initialStats = $derived(
		data.group
			? { filters: data.filters, stats: data.group.stats, evolution: data.group.evolution }
			: null
	);
	let fetchedStats = $state.raw(/** @type {LoadedStats & { source: unknown }|null} */ (null));
	const loadedStats = $derived(
		fetchedStats?.source === data.group && fetchedStats.filters !== initialStats?.filters
			? fetchedStats
			: initialStats
	);
	let refreshing = $state(false);
	let failedRefresh = $state(/** @type {{ message: string, updates: Record<string, string|null> }|null} */ (null));

	const group = $derived(
		data.group && loadedStats
			? { ...data.group, stats: loadedStats.stats, evolution: loadedStats.evolution }
			: null
	);
	const hasGroup = $derived(!!group);

	setCoverageTracking(() => group?.stats.coverage);
	setMatchdayTypeContext(() => group?.stats.matchday_types);

	const error = $derived(publicErrorMessage(data.status));

	$effect(() => {
		const loaded = data.group;
		if (loaded) untrack(() => rememberGroup(slug, token, data.filters, loaded));
	});

	const statsFilters = $derived(statsFilterQuery(page.url.searchParams));

	/** @param {string} filters */
	function filterUpdates(filters) {
		const params = new URLSearchParams(filters);
		return Object.fromEntries(STATS_PARAMS.map((key) => [key, params.get(key)]));
	}

	$effect(() => {
		const filters = statsFilters;
		const [loaded, source] = untrack(() => [loadedStats, data.group]);
		if (!loaded || filters === loaded.filters) return;
		let current = true;
		refreshing = true;
		fetchPublicStats(fetch, slug, token, filters).then(({ data: fresh, status }) => {
			if (!current) return;
			refreshing = false;
			if (fresh) {
				failedRefresh = null;
				fetchedStats = { filters, source, ...fresh };
				return;
			}
			failedRefresh = {
				message: status === 0 ? t('public.offline') : statusMessage(status),
				updates: filterUpdates(filters)
			};
			replaceParams(filterUpdates(loaded.filters));
		});
		return () => {
			current = false;
			refreshing = false;
		};
	});

	function retryRefresh() {
		const updates = failedRefresh?.updates;
		failedRefresh = null;
		if (updates) replaceParams(updates);
	}

	const view = createGroupView({ tabIds: PUBLIC_TAB_IDS, defaultTab: DEFAULT_TAB });

	const tabs = $derived(publicTabs().map((tab) => ({ ...tab, href: view.tabHref(tab.id) })));

	const matchdayType = $derived(matchdayTypeParam(page.url.searchParams));
	const period = $derived(periodParam(page.url.searchParams));

	/** @param {number} playerId */
	const playerHref = (playerId) =>
		withQuery(`/g/${slug}/players/${playerId}`, profileQuery);

	const tokenQuery = $derived(token ? `t=${encodeURIComponent(token)}` : '');

	const players = $derived(
		(data.group?.players ?? []).map((player) => ({
			id: player.id,
			name: player.name,
			photoUrl: publicPhotoUrl(slug, player.id, player.photo_version, token)
		}))
	);

	const filterQuery = $derived(
		[tokenQuery, viewFilterQuery(page.url.searchParams)].filter(Boolean).join('&')
	);
	const profileQuery = $derived(
		[tokenQuery, viewLinkQuery(page.url.searchParams, tabDefaultMatchdayType(view.tab))]
			.filter(Boolean)
			.join('&')
	);

	let timeline = $state(/** @type {import('$lib/types.js').Timeline|null} */ (null));
	/** @type {Map<string, import('$lib/types.js').Timeline>} */
	const timelines = new Map();

	const base = $derived(`/public/${encodeURIComponent(slug)}`);

	const feed = createMatchdayFeed({
		path: () => withQuery(`${base}/matchdays`, tokenQuery),
		first: () => (data.group ? { request: data.listRequest, page: data.group.matchdays } : null),
		active: () => view.tab === 'matchdays'
	});
	const filterSuffix = $derived(filterQuery ? `?${filterQuery}` : '');

	$effect(() => {
		const path = `${base}/timeline${filterSuffix}`;
		if (!hasGroup || view.tab !== 'stats') return;
		const cached = timelines.get(path);
		if (cached) {
			timeline = cached;
			return;
		}
		let current = true;
		get(path)
			.then((tl) => {
				timelines.set(path, tl);
				if (current) timeline = tl;
			})
			.catch(() => {
				if (current) timeline = null;
			});
		return () => {
			current = false;
		};
	});

	const title = $derived(group ? t('title.public', { name: group.name }) : t('title.home'));
	const metaDescription = $derived.by(() => {
		if (!group) return '';
		const counts = t('public.metaCounts', {
			matchdays: t('group.matchdayCount', { count: group.matchdays.total }),
			players: t('group.playerCount', { count: players.length })
		});
		return [group.description.replace(/\.+$/, ''), counts, t('public.metaTagline')]
			.filter(Boolean)
			.join('. ');
	});
	const shareUrl = $derived(page.url.origin + page.url.pathname);
</script>

<svelte:head>
	<title>{title}</title>
	{#if group}
		<meta name="description" content={metaDescription} />
		<meta property="og:type" content="website" />
		<meta property="og:site_name" content="Peladex" />
		<meta property="og:title" content={title} />
		<meta property="og:description" content={metaDescription} />
		<meta property="og:url" content={shareUrl} />
		<meta property="og:image" content={`${page.url.origin}/og.png`} />
		<meta property="og:image:width" content="1200" />
		<meta property="og:image:height" content="630" />
		<meta name="twitter:card" content="summary_large_image" />
	{/if}
	<meta name="robots" content="noindex" />
</svelte:head>

{#if error}
	<div class="card mx-auto max-w-(--form-width) items-center gap-4 bg-base-100 px-5 py-12 text-center">
		<p class="text-base-content/65">{error}</p>
		<a href="/" class="btn">{t('error.home')}</a>
	</div>
{:else if group}
	<PublicGroupHeader name={group.name} description={group.description} publicPage={!token} />

	<div {@attach revealActiveTab(view.tab)}>
		<Tabs
			{tabs}
			value={view.tab}
			onchange={view.setTab}
			label={t('tab.sections')}
			controls="public-panel"
			idPrefix="ptab"
			center
			class="mb-4 sm:mb-6"
		/>
	</div>

	{#if hasViewFilters(view.tab) && feed.total > 0}
		<ViewFilters
			days={group.stats.matchday_types}
			mixedDays={group.matchdays.mixed_types}
			narrow={view.tab === 'matchdays'}
			defaultMatchdayType={tabDefaultMatchdayType(view.tab) ?? undefined}
			unit={hasUnitFilter(view.tab)}
			presenceStats={hasPresenceFilter(view.tab) ? group.stats : undefined}
		/>
	{/if}

	{#if failedRefresh}
		<div class="alert alert-soft alert-error mb-4 flex flex-wrap justify-between" role="alert">
			<span>{t('group.refreshFailed', { message: failedRefresh.message })}</span>
			<button type="button" class="btn btn-sm whitespace-nowrap" onclick={retryRefresh}>
				{t('common.retry')}
			</button>
		</div>
	{/if}

	<div
		id="public-panel"
		role="tabpanel"
		aria-labelledby={`ptab-${view.tab}`}
		aria-busy={refreshing}
		class:refreshing={refreshing && view.tab !== 'matchdays'}
		bind:this={view.panel}
	>
		{#if view.tab === 'matchdays'}
			<MatchdaysList
				{feed}
				{players}
				venues={group.venues}
				showMismatch={false}
				{playerHref}
				photoUrl={(playerId, version) => publicPhotoUrl(slug, playerId, version, token)}
				groupName={group.name}
				shareLink={`${shareUrl}${token ? `?t=${encodeURIComponent(token)}` : ''}`}
			/>
		{:else if feed.total === 0}
			<div class="card mx-auto max-w-(--form-width) bg-base-100 px-5 py-12 text-center">
				<p class="text-base-content/65">{t('day.noMatchdays')}</p>
			</div>
		{:else}
			<GroupAnalysisPanel
				{view}
				stats={group.stats}
				evolution={group.evolution}
				{timeline}
				comboRoot={base}
				comboAccess={tokenQuery}
				{players}
				{period}
				{matchdayType}
				{playerHref}
			/>
		{/if}
	</div>
{/if}

<style>
	.refreshing {
		opacity: 0.6;
		transition: opacity 150ms 150ms;
	}
</style>
