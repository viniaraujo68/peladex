<script>
	import { Skeleton, Tabs } from '@viniaraujo68/plinth/components';
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { del, get, errorMessage, errorStatus } from '$lib/http.js';
	import { auth } from '$lib/stores/auth.svelte.js';
	import { formatMatchdayDate } from '$lib/format.svelte.js';
	import { goToLogin } from '$lib/user.js';
	import { setCoverageTracking } from '$lib/tracking.svelte.js';
	import { revealActiveTab } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import GroupSettings from '$lib/components/GroupSettings.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import GroupAnalysisPanel from '$lib/components/GroupAnalysisPanel.svelte';
	import MatchdaysList from '$lib/components/MatchdaysList.svelte';
	import OwnerGroupHeader from '$lib/components/OwnerGroupHeader.svelte';
	import {
		DEFAULT_TAB,
		OWNER_TAB_IDS,
		hasPresenceFilter,
		hasUnitFilter,
		hasViewFilters,
		tabDefaultMatchdayType,
		ownerTabs
	} from '$lib/groupTabs.js';
	import ViewFilters from '$lib/components/ViewFilters.svelte';
	import { matchdayTypeParam, setMatchdayTypeContext } from '$lib/matchdayType.js';
	import {
	createMatchdayFeed,
	DEFAULT_PAGE_SIZE,
	matchdayListQuery,
	MAX_PAGE_SIZE
} from '$lib/matchdayFeed.svelte.js';
	import { createGroupView, withQuery } from '$lib/groupView.svelte.js';
	import { periodParam, viewFilterQuery, viewLinkQuery } from '$lib/period.js';
	import { groupShareLink } from '$lib/share.js';
	import { ownerPhotoUrl } from '$lib/photo.js';

	const groupId = $derived(/** @type {string} */ (page.params.id));

	setCoverageTracking(() => stats?.coverage);
	setMatchdayTypeContext(() => stats?.matchday_types);

	let group = $state(/** @type {import('$lib/types.js').Group|null} */ (null));
	let firstDays = $state.raw(/** @type {import('$lib/matchdayFeed.svelte.js').FirstPage|null} */ (null));
	let players = $state(/** @type {import('$lib/types.js').Player[]} */ ([]));
	let venues = $state(/** @type {import('$lib/types.js').Named[]} */ ([]));
	let positions = $state(/** @type {import('$lib/types.js').Position[]} */ ([]));
	let stats = $state(/** @type {import('$lib/types.js').Stats|null} */ (null));
	let evolution = $state(/** @type {import('$lib/types.js').Evolution|null} */ (null));
	let timeline = $state(/** @type {import('$lib/types.js').Timeline|null} */ (null));
	let loading = $state(true);
	let error = $state('');

	const matchdayType = $derived(matchdayTypeParam(page.url.searchParams));
	const period = $derived(periodParam(page.url.searchParams));

	const filterQuery = $derived(viewFilterQuery(page.url.searchParams));

	const view = createGroupView({ tabIds: OWNER_TAB_IDS, defaultTab: DEFAULT_TAB });
	const profileQuery = $derived(
		viewLinkQuery(page.url.searchParams, tabDefaultMatchdayType(view.tab))
	);

	const tabs = $derived(ownerTabs().map((tab) => ({ ...tab, href: view.tabHref(tab.id) })));

	const feed = createMatchdayFeed({
		path: () => `/groups/${groupId}/matchdays`,
		first: () => firstDays,
		active: () => view.tab === 'matchdays'
	});

	/** @param {number} [loaded] */
	async function fetchFirstDays(loaded = 0) {
		const query = matchdayListQuery(page.url.searchParams);
		const depth = loaded > DEFAULT_PAGE_SIZE ? `limit=${Math.min(loaded, MAX_PAGE_SIZE)}` : '';
		const search = [query, depth].filter(Boolean).join('&');
		return { query, page: await get(withQuery(`/groups/${groupId}/matchdays`, search)) };
	}

	/** @param {number} playerId */
	const playerHref = (playerId) =>
		withQuery(`/groups/${groupId}/players/${playerId}`, profileQuery);

	$effect(() => {
		if (auth.ready && !auth.user) goToLogin(page.url);
	});

	$effect(() => {
		if (groupId && auth.user) untrack(loadAll);
	});

	async function loadAll() {
		loading = true;
		error = '';
		try {
			[[group, firstDays, players, venues, positions], [stats, evolution, timeline]] =
				await Promise.all([
					Promise.all([
						get(`/groups/${groupId}`),
						fetchFirstDays(),
						get(`/groups/${groupId}/players`),
						get(`/groups/${groupId}/venues`),
						get(`/groups/${groupId}/positions`)
					]),
					fetchPeriod(filterQuery)
				]);
		} catch (e) {
			error = [403, 404, 422].includes(errorStatus(e)) ? t('group.accessDenied') : errorMessage(e);
		} finally {
			loading = false;
		}
	}

	/** @param {string} query */
	function fetchPeriod(query) {
		const suffix = query ? `?${query}` : '';
		return Promise.all([
			get(`/groups/${groupId}/stats${suffix}`),
			get(`/groups/${groupId}/evolution${suffix}`),
			get(`/groups/${groupId}/timeline${suffix}`)
		]);
	}

	/** @param {unknown} e */
	const refreshFailed = (e) =>
		toast.error(t('group.refreshFailed', { message: errorMessage(e) }));

	const ready = () => Boolean(groupId && auth.user) && untrack(() => stats !== null);

	$effect(() => {
		const query = filterQuery;
		if (!ready()) return;
		let current = true;
		fetchPeriod(query)
			.then((loaded) => {
				if (current) [stats, evolution, timeline] = loaded;
			})
			.catch((e) => current && refreshFailed(e));
		return () => {
			current = false;
		};
	});

	async function refreshData() {
		try {
			[firstDays, [stats, evolution, timeline]] = await Promise.all([
				fetchFirstDays(feed.stale ? 0 : feed.items.length),
				fetchPeriod(filterQuery)
			]);
		} catch (e) {
			toast.error(t('group.refreshFailed', { message: errorMessage(e) }));
		}
	}

	/** @param {import('$lib/types.js').Group} [updated] */
	function onGroupChange(updated) {
		if (updated) group = group ? { ...group, ...updated } : updated;
		refreshData();
	}

	/** @param {import('$lib/types.js').Matchday} matchday */
	async function deleteMatchday(matchday) {
		const confirmed = await confirm({
			title: t('day.deleteTitle', { date: formatMatchdayDate(matchday.date) }),
			description: t('day.deleteBody'),
			confirmLabel: t('common.delete'),
			danger: true
		});
		if (!confirmed) return;
		try {
			await del(`/groups/${groupId}/matchdays/${matchday.id}`);
		} catch (e) {
			toast.error(t('day.deleteFailed', { message: errorMessage(e) }));
			return;
		}
		toast.success(t('toast.matchdayDeleted'));
		await refreshData();
	}
</script>

<svelte:head>
	<title>{group ? t('title.group', { name: group.name }) : t('title.home')}</title>
</svelte:head>

{#if loading}
	<div class="flex flex-col gap-4" role="status">
		<span class="sr-only">{t('common.loading')}</span>
		<Skeleton class="mx-auto h-[38px] w-[min(280px,70%)]" />
		<Skeleton class="mx-auto mb-2 h-3 w-[min(320px,80%)]" />
		<div class="mb-2 flex justify-center gap-1 border-b border-base-content/10 pb-2.5">
			{#each OWNER_TAB_IDS as id (id)}<Skeleton class="h-[18px] w-[72px]" />{/each}
		</div>
		{#each [0, 1, 2] as i (i)}
			<div class="card flex flex-col gap-2.5 bg-base-100 p-4">
				<Skeleton class="h-4 w-2/5" />
				<div class="flex gap-1.5">
					<Skeleton class="h-[22px] w-[68px]" rounded="full" />
					<Skeleton class="h-[22px] w-[68px]" rounded="full" />
					<Skeleton class="h-[22px] w-[68px]" rounded="full" />
				</div>
			</div>
		{/each}
	</div>
{:else if error}
	<div class="alert alert-soft alert-error">{error}</div>
	<a href="/" class="btn mt-4">{t('group.back')}</a>
{:else if group && stats && evolution}
	<OwnerGroupHeader {groupId} name={group.name} description={group.description} />

	<div {@attach revealActiveTab(view.tab)}>
		<Tabs
			{tabs}
			bind:value={() => view.tab, view.setTab}
			label={t('tab.sections')}
			idPrefix="tab"
			controls="group-panel"
			center
			class="mb-6"
		/>
	</div>

	{#if hasViewFilters(view.tab) && !(view.tab === 'matchdays' && feed.total === 0)}
		<ViewFilters
			days={stats.matchday_types}
			mixedDays={feed.mixedTypes}
			narrow={view.tab === 'matchdays'}
			defaultMatchdayType={tabDefaultMatchdayType(view.tab) ?? undefined}
			unit={hasUnitFilter(view.tab)}
			presenceStats={hasPresenceFilter(view.tab) ? stats : undefined}
		/>
	{/if}

	{#if feed.mismatchCount > 0 && view.tab === 'matchdays'}
		<div class="warnrow">
			<span class="badge badge-soft badge-warning warn">
				<Icon name="warning" class="h-[1lh] w-[1em] shrink-0" />
				{t('group.mismatch', { count: feed.mismatchCount })}
			</span>
		</div>
	{/if}

	<div
		id="group-panel"
		role="tabpanel"
		aria-labelledby={`tab-${view.tab}`}
		bind:this={view.panel}
	>
		{#if view.tab === 'matchdays' && feed.total === 0}
			<div class="card mx-auto max-w-(--form-width) bg-base-100 px-5 py-12 text-center">
				<p class="text-base-content/65">{t('group.noMatchdays')}</p>
			</div>
		{:else if view.tab === 'matchdays'}
			<MatchdaysList
				{feed}
				{players}
				{venues}
				editable
				showMismatch
				groupName={group.name}
				shareLink={groupShareLink(page.url.origin, group)}
				{playerHref}
				photoUrl={(playerId, version) => ownerPhotoUrl(groupId, playerId, version)}
				onEdit={(m) => goto(`/groups/${groupId}/matchdays/new?edit=${m.id}`)}
				onDelete={deleteMatchday}
			/>
		{:else if view.tab === 'settings'}
			<GroupSettings {group} bind:players bind:venues {positions} onchange={onGroupChange} />
		{:else}
			<GroupAnalysisPanel
				{view}
				{stats}
				{evolution}
				{timeline}
				comboRoot={`/groups/${groupId}`}
				players={players.map((p) => ({
					id: p.id,
					name: p.name,
					photoUrl: ownerPhotoUrl(groupId, p.id, p.photo_version)
				}))}
				{period}
				{matchdayType}
				{playerHref}
			/>
		{/if}
	</div>
{/if}

<style>
	.warnrow {
		margin: -14px 0 20px;
	}
	.warn {
		display: inline-flex;
		align-items: flex-start;
		height: auto;
		padding: 6px 12px;
		font-size: 0.8rem;
		text-align: left;
		line-height: 1.35;
		white-space: normal;
		max-width: 100%;
	}
	@media (max-width: 560px) {
		.warnrow {
			margin-top: -6px;
		}
	}
	:global(.viewfilters) + .warnrow,
	:global(.vf-range) + .warnrow,
	:global(.vf-hint) + .warnrow {
		margin-top: -4px;
	}
</style>
