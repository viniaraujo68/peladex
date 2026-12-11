<script>
	import { periodParam, viewFilterQuery } from '$lib/period.js';
	import { publicErrorMessage } from '$lib/publicApi.js';
	import { publicPhotoUrl } from '$lib/photo.js';
	import { page } from '$app/state';
	import { get } from '$lib/http.js';
	import { revealActiveTab } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import { setGroupTracking } from '$lib/tracking.svelte.js';
	import GroupAnalysisPanel from '$lib/components/GroupAnalysisPanel.svelte';
	import MatchdaysList from '$lib/components/MatchdaysList.svelte';
	import { Tabs } from '@viniaraujo68/plinth/components';
	import PublicGroupHeader from '$lib/components/PublicGroupHeader.svelte';
	import {
		DEFAULT_TAB,
		PUBLIC_TAB_IDS,
		hasUnitFilter,
		hasViewFilters,
		tabDefaultMatchdayType,
		publicTabs,
		unitFilterTitle
	} from '$lib/groupTabs.js';
	import ViewFilters from '$lib/components/ViewFilters.svelte';
	import { matchdayTypeParam, mixesMatchdayTypes, setMatchdayTypeContext } from '$lib/matchdayType.js';
	import { createGroupView, withQuery } from '$lib/groupView.svelte.js';

	/** @type {{ data: { group: import('$lib/types.js').PublicGroup|null, status: number } }} */
	let { data } = $props();

	const group = $derived(data.group);
	const hasGroup = $derived(!!group);
	const token = $derived(page.url.searchParams.get('t'));

	setGroupTracking(() => group);
	setMatchdayTypeContext(() => group?.stats.matchday_types);
	const slug = $derived(/** @type {string} */ (page.params.slug));

	const error = $derived(publicErrorMessage(data.status));

	const view = createGroupView({ tabIds: PUBLIC_TAB_IDS, defaultTab: DEFAULT_TAB });

	const tabs = $derived(publicTabs());

	const matchdayType = $derived(matchdayTypeParam(page.url.searchParams));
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
		[tokenQuery, viewFilterQuery(page.url.searchParams, tabDefaultMatchdayType(view.tab))]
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
			days={group.stats.matchday_types}
			mixedDays={mixesMatchdayTypes(group.matchdays)}
			narrow={view.tab === 'matchdays'}
			defaultMatchdayType={tabDefaultMatchdayType(view.tab) ?? undefined}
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
		{#if view.tab === 'matchdays'}
			<MatchdaysList
				matchdays={group.matchdays}
				{period}
				matchdayType={matchdayType ?? 'all'}
				showMismatch={false}
				{playerHref}
				photoUrl={(playerId, version) => publicPhotoUrl(slug, playerId, version, token)}
				groupName={group.name}
				shareLink={`${shareUrl}${token ? `?t=${encodeURIComponent(token)}` : ''}`}
			/>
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
