<script>
	import { periodParam, viewFilterQuery } from '$lib/period.js';
	import { publicErrorMessage } from '$lib/publicApi.js';
	import { publicPhotoUrl } from '$lib/photo.js';
	import { page } from '$app/state';
	import { get } from '$lib/http.js';
	import { revealActiveTab } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import { setGroupTracking } from '$lib/tracking.svelte.js';
	import GroupStats from '$lib/components/GroupStats.svelte';
	import CombosTab from '$lib/components/CombosTab.svelte';
	import PlayersTab from '$lib/components/PlayersTab.svelte';
	import RankingTab from '$lib/components/RankingTab.svelte';
	import TimelineCharts from '$lib/components/TimelineCharts.svelte';
	import MatchdaysList from '$lib/components/MatchdaysList.svelte';
	import { Tabs } from '@viniaraujo68/plinth/components';
	import PublicGroupHeader from '$lib/components/PublicGroupHeader.svelte';
	import {
		DEFAULT_TAB,
		PUBLIC_TAB_IDS,
		hasUnitFilter,
		hasViewFilters,
		tabDefaultDayType,
		publicTabs,
		unitFilterTitle
	} from '$lib/groupTabs.js';
	import ViewFilters from '$lib/components/ViewFilters.svelte';
	import { dayTypeParam, mixesDayTypes, setDayTypeContext } from '$lib/dayType.js';
	import { createGroupView, withQuery } from '$lib/groupView.svelte.js';

	/** @type {{ data: { group: import('$lib/types.js').PublicGroup|null, status: number } }} */
	let { data } = $props();

	const group = $derived(data.group);
	const hasGroup = $derived(!!group);
	const token = $derived(page.url.searchParams.get('t'));

	setGroupTracking(() => group);
	setDayTypeContext(() => group?.stats.days);
	const slug = $derived(/** @type {string} */ (page.params.slug));

	const error = $derived(publicErrorMessage(data.status));

	const view = createGroupView({ tabIds: PUBLIC_TAB_IDS, defaultTab: DEFAULT_TAB });

	const tabs = $derived(publicTabs());

	const dayType = $derived(dayTypeParam(page.url.searchParams));
	const period = $derived(periodParam(page.url.searchParams));

	/** @param {number} playerId */
	const playerHref = (playerId) =>
		withQuery(`/g/${slug}/players/${playerId}`, profileQuery);

	const tokenQuery = $derived(token ? `t=${encodeURIComponent(token)}` : '');

	const players = $derived([
		...new Map(
			(group?.matchdays ?? [])
				.flatMap((matchday) => matchday.standings.flatMap((standing) => standing.members))
				.map((member) => [member.player_id, { id: member.player_id, name: member.name }])
		).values()
	]);

	const filterQuery = $derived(
		[tokenQuery, viewFilterQuery(page.url.searchParams)].filter(Boolean).join('&')
	);
	const profileQuery = $derived(
		[tokenQuery, viewFilterQuery(page.url.searchParams, tabDefaultDayType(view.tab))]
			.filter(Boolean)
			.join('&')
	);

	let timeline = $state(/** @type {import('$lib/types.js').Timeline|null} */ (null));

	const base = $derived(`/public/${encodeURIComponent(slug)}`);
	const filterSuffix = $derived(filterQuery ? `?${filterQuery}` : '');

	$effect(() => {
		const root = base;
		const suffix = filterSuffix;
		if (!hasGroup) return;
		let current = true;
		get(`${root}/timeline${suffix}`)
			.then((tl) => {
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
			matchdays: t('group.matchdayCount', { count: group.matchdays.length }),
			players: t('group.playerCount', { count: group.stats.ranking.length })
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
	{/if}
	<meta name="robots" content="noindex" />
</svelte:head>

{#if error}
	<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">{error}</div>
{:else if group}
	<PublicGroupHeader name={group.name} description={group.description} />

	<div {@attach revealActiveTab(view.tab)}>
		<Tabs
			{tabs}
			value={view.tab}
			onchange={view.setTab}
			label={t('tab.sections')}
			controls="public-panel"
			idPrefix="ptab"
			center
			class="mb-6"
		/>
	</div>

	{#if hasViewFilters(view.tab)}
		<ViewFilters
			days={group.stats.days}
			mixedDays={mixesDayTypes(group.matchdays)}
			narrow={view.tab === 'matchdays'}
			defaultDayType={tabDefaultDayType(view.tab) ?? undefined}
			unit={hasUnitFilter(view.tab, group.track_scorers)}
			unitTitle={unitFilterTitle(view.tab, group.track_scorers && group.track_assists)}
		/>
	{/if}

	<div
		id="public-panel"
		role="tabpanel"
		aria-labelledby={`ptab-${view.tab}`}
		bind:this={view.panel}
	>
		{#if view.tab === 'ranking'}
			<RankingTab stats={group.stats} {view} {playerHref} />
		{:else if view.tab === 'players'}
			<PlayersTab stats={group.stats} evolution={group.evolution} {view} {playerHref} />
		{:else if view.tab === 'combos'}
			<CombosTab
				root={base}
				access={tokenQuery}
				ranking={group.stats.ranking}
				{players}
				{period}
				{dayType}
				{playerHref}
			/>
		{:else if view.tab === 'stats'}
			<div class="flex flex-col gap-4">
				<GroupStats stats={group.stats} />
				{#if timeline}
					<TimelineCharts {timeline} />
				{/if}
			</div>
		{:else if view.tab === 'matchdays'}
			<MatchdaysList
				matchdays={group.matchdays}
				{period}
				dayType={dayType ?? 'all'}
				showMismatch={false}
				{playerHref}
				photoUrl={(playerId, version) => publicPhotoUrl(slug, playerId, version, token)}
				groupName={group.name}
				shareLink={`${shareUrl}${token ? `?t=${encodeURIComponent(token)}` : ''}`}
			/>
		{/if}
	</div>
{/if}
