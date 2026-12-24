<script>
	import { Skeleton, Tabs } from '@viniaraujo68/plinth/components';
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { ApiError, get, errorMessage, errorStatus } from '$lib/http.js';
	import { auth } from '$lib/stores/auth.svelte.js';
	import { goToLogin } from '$lib/user.js';
	import { revealActiveTab } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import PlayerProfile from '$lib/components/PlayerProfile.svelte';
	import PlayerTitle from '$lib/components/PlayerTitle.svelte';
	import ViewFilters from '$lib/components/ViewFilters.svelte';
	import { ownerTabs } from '$lib/groupTabs.js';
	import { setMatchdayTypeContext } from '$lib/matchdayType.js';
	import { withQuery } from '$lib/groupView.svelte.js';
	import { viewFilterQuery, viewLinkQuery } from '$lib/period.js';
	import { ownerPhotoUrl } from '$lib/photo.js';

	const groupId = $derived(/** @type {string} */ (page.params.id));
	const playerId = $derived(/** @type {string} */ (page.params.playerId));

	let group = $state(/** @type {import('$lib/types.js').Group|null} */ (null));
	let detail = $state(/** @type {import('$lib/types.js').PlayerDetail|null} */ (null));
	let stats = $state(/** @type {import('$lib/types.js').Stats|null} */ (null));
	let evolution = $state(/** @type {import('$lib/types.js').Evolution|null} */ (null));
	let minMatchdays = $state(3);
	let mixedDays = $state(false);
	let loading = $state(true);
	let refreshing = $state(false);
	let shownQuery = $state('');
	let requests = 0;

	setMatchdayTypeContext(() => detail?.matchday_types);
	let error = $state('');

	const filterQuery = $derived(viewFilterQuery(page.url.searchParams));
	const linkQuery = $derived(viewLinkQuery(page.url.searchParams));

	/** @param {number} id */
	const playerHref = (id) => withQuery(`/groups/${groupId}/players/${id}`, linkQuery);

	/** @param {string} tab */
	const tabHref = (tab) => withQuery(`/groups/${groupId}?tab=${tab}`, linkQuery);
	/** @param {string} board */
	const boardHref = (board) => `${tabHref('players')}&focus=${board}`;

	$effect(() => {
		if (auth.ready && !auth.user) goToLogin(page.url);
	});

	$effect(() => {
		if (!groupId || !auth.user) return;
		get(`/groups/${groupId}/matchdays?limit=1`)
			.then((days) => (mixedDays = days.mixed_types))
			.catch(() => {});
	});

	$effect(() => {
		const days = minMatchdays;
		const query = filterQuery;
		const group_ = groupId;
		const player_ = playerId;
		if (group_ && player_ && auth.user) untrack(() => load(days, query));
	});

	/** @param {unknown} e */
	function loadError(e) {
		const status = errorStatus(e);
		if (status === 403 || (e instanceof ApiError && e.code === 'group_not_found')) {
			return t('group.accessDenied');
		}
		if (status === 422 || (status === 404 && !(e instanceof ApiError && e.code))) {
			return t('group.playerNotFound');
		}
		return errorMessage(e);
	}

	/** @param {number} days @param {string} query */
	async function load(days, query) {
		const request = ++requests;
		loading = detail === null;
		refreshing = !loading;
		error = '';
		try {
			const loaded = await Promise.all([
				group?.id === Number(groupId) ? group : get(`/groups/${groupId}`),
				get(`/groups/${groupId}/players/${playerId}/detail?${[`min_matchdays=${days}`, query].filter(Boolean).join('&')}`),
				get(`/groups/${groupId}/stats${query ? `?${query}` : ''}`),
				get(`/groups/${groupId}/evolution${query ? `?${query}` : ''}`)
			]);
			if (request !== requests) return;
			[group, detail, stats, evolution] = loaded;
			shownQuery = query;
		} catch (e) {
			if (request !== requests) return;
			error = loadError(e);
		} finally {
			if (request === requests) loading = refreshing = false;
		}
	}
</script>

<svelte:head>
	<title>{detail ? t('title.player', { name: detail.name }) : t('title.home')}</title>
</svelte:head>

{#if group}
	<a href={tabHref('players')} class="mb-2 inline-block text-sm text-base-content/80 hover:text-base-content">
		← {group.name}
	</a>
	<div {@attach revealActiveTab('players')}>
		<Tabs
			tabs={ownerTabs().map((tab) => ({ ...tab, href: tabHref(tab.id) }))}
			value="players"
			onchange={(tab) => goto(tabHref(tab))}
			label={t('tab.sections')}
			idPrefix="tab"
			controls="group-panel"
			class="mb-6"
		/>
	</div>
{/if}

{#if detail}
	<ViewFilters days={detail.matchday_types} {mixedDays} presenceStats={stats ?? undefined} />
{/if}

<div
	id="group-panel"
	class="panel"
	class:refreshing
	role="tabpanel"
	aria-labelledby="tab-players"
	aria-busy={refreshing}
>
	{#if loading}
		<div class="flex flex-col gap-4" role="status">
			<span class="sr-only">{t('common.loading')}</span>
			<div class="grid gap-3" style="grid-template-columns: repeat(auto-fit, minmax(140px, 1fr))">
				{#each [0, 1, 2, 3] as i (i)}<Skeleton class="h-[86px]" />{/each}
			</div>
			<Skeleton class="h-[300px]" />
		</div>
	{:else if error}
		<div class="alert alert-soft alert-error">{error}</div>
		<a href={group ? tabHref('players') : '/'} class="btn mt-4">
			{group ? `← ${group.name}` : t('group.back')}
		</a>
	{:else if detail && stats && evolution}
		<PlayerTitle
			name={detail.name}
			summary={detail.summary}
			{stats}
			age={detail.age}
			positions={detail.positions}
			photoUrl={ownerPhotoUrl(groupId, detail.player_id, detail.photo_version)}
		/>
		{#key shownQuery}
			<PlayerProfile
				{detail}
				{stats}
				{evolution}
				{boardHref}
				{minMatchdays}
				onMinMatchdays={(value) => (minMatchdays = value)}
				{playerHref}
			/>
		{/key}
	{/if}
</div>

<style>
	.panel {
		transition: opacity 0.15s;
	}
	.refreshing {
		opacity: 0.5;
	}
</style>
