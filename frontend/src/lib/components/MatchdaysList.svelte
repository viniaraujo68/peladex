<script>
	import { Combobox, MultiSelect, Paginator } from '@viniaraujo68/plinth/components';
	import { withSearchParams } from '@viniaraujo68/plinth/routing';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { replaceParams } from '$lib/groupView.svelte.js';
	import { pageUpdate, playersParam, venueParam } from '$lib/matchdayFeed.svelte.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';
	import MatchdayCard from './MatchdayCard.svelte';

	/**
	 * @type {{
	 *   feed: import('$lib/matchdayFeed.svelte.js').MatchdayFeed,
	 *   players: import('$lib/types.js').Named[],
	 *   venues: import('$lib/types.js').Named[],
	 *   editable?: boolean,
	 *   showMismatch?: boolean,
	 *   newHref?: string,
	 *   playerHref?: (playerId: number) => string,
	 *   photoUrl?: (playerId: number, version: string|null) => string|null,
	 *   groupName?: string,
	 *   shareLink?: string,
	 *   onEdit?: (m: import('$lib/types.js').Matchday) => void,
	 *   onDelete?: (m: import('$lib/types.js').Matchday) => void
	 * }}
	 */
	let {
		feed,
		players,
		venues,
		editable = false,
		showMismatch = true,
		newHref = '',
		playerHref,
		photoUrl,
		groupName = '',
		shareLink = '',
		onEdit,
		onDelete
	} = $props();

	let filtersOpen = $state(false);
	let list = $state(/** @type {HTMLElement|undefined} */ (undefined));

	const pagerLabels = $derived({
		navigation: t('pager.navigation'),
		previous: t('pager.previous'),
		next: t('pager.next'),
		page: (/** @type {number} */ number) => t('pager.page', { page: number })
	});

	/** @param {number} number */
	async function goToPage(number) {
		await goto(withSearchParams(page.url, pageUpdate(number)), {
			keepFocus: true,
			noScroll: true
		});
		list?.scrollIntoView({ block: 'start' });
	}

	/** @param {{ venue?: string|null, players?: string|null }} updates */
	const setFilters = (updates) => replaceParams({ ...updates, page: null });

	/** @param {string} value */
	const setVenueFilter = (value) => setFilters({ venue: value || null });
	/** @param {string[]} ids */
	const setPickedPlayers = (ids) => setFilters({ players: ids.length ? ids.join(',') : null });

	/** @param {import('$lib/types.js').Named[]} named */
	const byName = (named) => [...named].sort((a, b) => a.name.localeCompare(b.name, localeTag()));

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const venueOptions = $derived([
		{ value: '', label: t('common.all') },
		...byName(venues).map((v) => ({ value: String(v.id), label: v.name }))
	]);

	const venueFilter = $derived(
		venueParam(page.url.searchParams)
			.filter((id) => venues.some((v) => v.id === id))
			.join('')
	);
	const pickedPlayers = $derived(
		playersParam(page.url.searchParams)
			.filter((id) => players.some((p) => p.id === id))
			.map(String)
	);
	const selectedPlayers = $derived(new Set(pickedPlayers.map(Number)));

	$effect(() => {
		if (feed.total === 0) return;
		const params = page.url.searchParams;
		const venue = venueFilter || null;
		const picked = pickedPlayers.length ? pickedPlayers.join(',') : null;
		if (venue !== params.get('venue') || picked !== params.get('players')) {
			replaceParams({ venue, players: picked });
		}
	});

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const playerOptions = $derived(
		byName(players).map((p) => ({ value: String(p.id), label: p.name }))
	);

	const activeFilterCount = $derived(
		(venueFilter !== '' ? 1 : 0) + selectedPlayers.size
	);
	const activeSummary = $derived(
		[
			venues.find((v) => String(v.id) === venueFilter)?.name,
			...players.filter((p) => selectedPlayers.has(p.id)).map((p) => p.name)
		]
			.filter(Boolean)
			.join(', ')
	);

	const listVisible = $derived(!(feed.stale && feed.error));

	function clearFilters() {
		setFilters({ venue: null, players: null });
	}
</script>

{#if feed.total === 0}
	<div class="card mx-auto max-w-(--form-width) items-center gap-4 bg-base-100 px-5 py-12 text-center">
		<p class="text-base-content/65">{t(newHref ? 'day.noMatches' : 'day.noMatchdays')}</p>
		{#if newHref}
			<div class="flex flex-wrap justify-center gap-2">
				<a href={newHref} class="btn btn-primary">{t('group.newMatchday')}</a>
			</div>
		{/if}
	</div>
{:else}
	<div class="matchday-list" bind:this={list}>
		<div class="card filters bg-base-100 px-4 py-2">
			<button
				type="button"
				class="fsummary"
				aria-expanded={filtersOpen}
				aria-controls="matchday-filters"
				onclick={() => (filtersOpen = !filtersOpen)}
			>
				<span class="fs-label">{t('filters.title')}</span>
				<span class="fs-active">{activeSummary}</span>
				{#if activeFilterCount > 0}
					<span class="badge badge-soft badge-primary flex-none">{activeFilterCount}</span>
				{/if}
				<span class="fs-caret" class:open={filtersOpen}><Icon name="chevron" /></span>
			</button>

			<div class="fbody" id="matchday-filters" class:open={filtersOpen}>
				{#if venues.length > 1}
					<div class="ftop">
						<div class="frow">
							<label class="flabel" id="vf-label" for="vf">{t('day.venue')}</label>
							<Combobox
								id="vf"
								bind:value={() => venueFilter, (value) => setVenueFilter(value ?? '')}
								options={venueOptions}
								aria-labelledby="vf-label"
								placeholder={t('day.venue')}
								clearable={venueFilter !== ''}
								clearLabel={t('common.remove')}
								class="w-full"
							/>
						</div>
					</div>
				{/if}

				{#if players.length}
					<div class="fplayers">
						<label class="flabel" for="player-filter">{t('settings.players')}</label>
						<MultiSelect
							id="player-filter"
							options={playerOptions}
							bind:value={() => pickedPlayers, setPickedPlayers}
							placeholder={t('filters.playerSearch')}
							searchPlaceholder={t('filters.playerSearch')}
							emptyLabel={t('day.playerNoMatch')}
							removeLabel={(label) => `${t('common.remove')} ${label}`}
							class="w-full"
						/>
					</div>
				{/if}

				<div class="fbottom">
					<span class="text-xs text-base-content/65">
						{t('filters.count', { shown: feed.matching, total: feed.total })}
					</span>
					{#if activeFilterCount > 0}
						<button type="button" class="btn btn-ghost btn-xs max-sm:btn-sm" onclick={clearFilters}>
							{t('import.clear')}
						</button>
					{/if}
				</div>
			</div>
		</div>

		{#if feed.error}
			<div class="alert alert-soft alert-error flex flex-wrap justify-between" role="alert">
				<span>{t('group.refreshFailed', { message: feed.error })}</span>
				<button type="button" class="btn btn-sm whitespace-nowrap" onclick={feed.retry}>
					{t('common.retry')}
				</button>
			</div>
		{/if}

		{#if listVisible && feed.matching === 0}
			<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">
				{t('day.noneWithFilters')}
			</div>
		{:else if listVisible}
			<div class="days" class:refreshing={feed.loading} aria-busy={feed.loading}>
				{#key feed.shownQuery}
					{#each feed.items as matchday, index (matchday.id)}
						<MatchdayCard
							{matchday}
							{editable}
							{showMismatch}
							{playerHref}
							{photoUrl}
							{groupName}
							{shareLink}
							{onEdit}
							{onDelete}
							open={index === 0 && feed.page === 1}
						/>
					{/each}
				{/key}
			</div>
			{#if feed.pages > 1}
				<div class="pager">
					<Paginator
						pageNumber={feed.page}
						totalPages={feed.pages}
						onPageChange={goToPage}
						labels={pagerLabels}
					/>
				</div>
			{/if}
		{/if}
	</div>
{/if}

<style>
	.pager {
		align-self: center;
	}
	@media (pointer: coarse) {
		.pager :global(.btn) {
			min-width: 44px;
			height: 44px;
		}
	}
	.matchday-list,
	.days {
		display: flex;
		flex-direction: column;
		gap: 14px;
	}
	.days.refreshing {
		opacity: 0.6;
		transition: opacity 150ms 150ms;
	}
	.fsummary {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 100%;
		min-height: 40px;
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		cursor: pointer;
	}
	.fs-label {
		flex: none;
		font-weight: 600;
		font-size: 0.86rem;
	}
	.fs-active {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-align: left;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--ink-muted);
		font-size: 0.82rem;
	}
	.fs-caret {
		display: inline-flex;
		transition: transform 0.15s ease;
	}
	.fs-caret.open {
		transform: rotate(180deg);
	}
	.fbody {
		display: none;
		flex-direction: column;
		gap: 12px;
	}
	.fbody.open {
		display: flex;
		margin-block: 6px 8px;
	}
	.ftop {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
		gap: 10px;
	}
	.frow {
		display: flex;
		flex-direction: column;
		gap: 4px;
		min-width: 0;
	}
	.flabel {
		font-size: 0.68rem;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.05em;
		color: var(--ink-muted);
	}
	.fplayers {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.fbottom {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
	}
</style>
