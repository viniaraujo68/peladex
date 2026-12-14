<script>
	import { Combobox, MultiSelect } from '@viniaraujo68/plinth/components';
	import { page } from '$app/state';
	import { readIdListParam, replaceParams } from '$lib/groupView.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';
	import MatchdayCard from './MatchdayCard.svelte';

	/**
	 * @type {{
	 *   matchdays: import('$lib/types.js').Matchday[],
	 *   period: import('$lib/period.js').Period,
	 *   matchdayType: import('$lib/types.js').MatchdayType,
	 *   editable?: boolean,
	 *   showMismatch?: boolean,
	 *   newHref?: string,
	 *   importHref?: string,
	 *   playerHref?: (playerId: number) => string,
	 *   photoUrl?: (playerId: number, version: string|null) => string|null,
	 *   groupName?: string,
	 *   shareLink?: string,
	 *   onEdit?: (m: import('$lib/types.js').Matchday) => void,
	 *   onDelete?: (m: import('$lib/types.js').Matchday) => void
	 * }}
	 */
	let {
		matchdays,
		period,
		matchdayType,
		editable = false,
		showMismatch = true,
		newHref = '',
		importHref = '',
		playerHref,
		photoUrl,
		groupName = '',
		shareLink = '',
		onEdit,
		onDelete
	} = $props();

	let filtersOpen = $state(false);

	/** @param {string} value */
	const setVenueFilter = (value) => replaceParams({ venue: value || null });
	/** @param {string[]} ids */
	const setPickedPlayers = (ids) => replaceParams({ players: ids.length ? ids.join(',') : null });

	const venues = $derived.by(() => {
		/** @type {Map<number, string>} */
		const map = new Map();
		for (const m of matchdays) if (m.venue_id) map.set(m.venue_id, m.venue_name ?? '');
		return [...map]
			.map(([id, name]) => ({ id, name }))
			.sort((a, b) => a.name.localeCompare(b.name));
	});

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const venueOptions = $derived([
		{ value: '', label: t('common.all') },
		...venues.map((v) => ({ value: String(v.id), label: v.name }))
	]);

	const players = $derived.by(() => {
		/** @type {Map<number, string>} */
		const map = new Map();
		for (const m of matchdays) {
			for (const s of m.standings) {
				for (const member of s.members) map.set(member.player_id, member.name);
			}
		}
		return [...map]
			.map(([id, name]) => ({ id, name }))
			.sort((a, b) => a.name.localeCompare(b.name));
	});

	const venueFilter = $derived(
		readIdListParam(page.url.searchParams, 'venue')
			.filter((id) => venues.some((v) => v.id === id))
			.slice(0, 1)
			.join('')
	);
	const pickedPlayers = $derived(
		readIdListParam(page.url.searchParams, 'players')
			.filter((id) => players.some((p) => p.id === id))
			.map(String)
	);
	const selectedPlayers = $derived(new Set(pickedPlayers.map(Number)));

	$effect(() => {
		if (matchdays.length === 0) return;
		const params = page.url.searchParams;
		const venue = venueFilter || null;
		const picked = pickedPlayers.length ? pickedPlayers.join(',') : null;
		if (venue !== params.get('venue') || picked !== params.get('players')) {
			replaceParams({ venue, players: picked });
		}
	});

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const playerOptions = $derived(players.map((p) => ({ value: String(p.id), label: p.name })));

	const filtered = $derived(
		matchdays.filter((m) => {
			if (venueFilter && m.venue_id !== Number(venueFilter)) return false;
			if (period.from && m.date < period.from) return false;
			if (period.to && m.date > period.to) return false;
			if (matchdayType !== 'all' && m.single_match !== (matchdayType === 'single')) return false;
			if (selectedPlayers.size) {
				const present = new Set(
					m.standings.flatMap((s) => s.members.map((member) => member.player_id))
				);
				for (const pid of selectedPlayers) if (!present.has(pid)) return false;
			}
			return true;
		})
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

	const PAGE = 15;
	let shown = $state(PAGE);

	const filterKey = $derived(
		[venueFilter, pickedPlayers.join(','), period.from, period.to, matchdayType].join('|')
	);

	$effect(() => {
		filterKey;
		shown = PAGE;
	});

	const paged = $derived(filtered.slice(0, shown));

	function clearFilters() {
		replaceParams({ venue: null, players: null });
	}
</script>

{#if matchdays.length === 0}
	<div class="card mx-auto max-w-(--form-width) items-center gap-4 bg-base-100 px-5 py-12 text-center">
		<p class="text-base-content/65">{t(newHref ? 'day.noMatches' : 'day.noMatchdays')}</p>
		{#if newHref}
			<div class="flex flex-wrap justify-center gap-2">
				<a href={newHref} class="btn btn-primary">{t('group.newMatchday')}</a>
				{#if importHref}
					<a href={importHref} class="btn">{t('group.importText')}</a>
				{/if}
			</div>
		{/if}
	</div>
{:else}
	<div class="matchday-list">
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
						{t('filters.count', { shown: filtered.length, total: matchdays.length })}
					</span>
					{#if activeFilterCount > 0}
						<button type="button" class="btn btn-ghost btn-xs max-sm:btn-sm" onclick={clearFilters}>
							{t('import.clear')}
						</button>
					{/if}
				</div>
			</div>
		</div>

		{#if filtered.length === 0}
			<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">
				{t('day.noneWithFilters')}
			</div>
		{:else}
			{#key filterKey}
				{#each paged as matchday, index (matchday.id)}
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
						open={index === 0}
					/>
				{/each}
			{/key}
			{#if filtered.length > shown}
				<button class="btn btn-block" onclick={() => (shown += PAGE)}>
					{t('filters.showMore', { count: filtered.length - shown })}
				</button>
			{/if}
		{/if}
	</div>
{/if}

<style>
	.matchday-list {
		display: flex;
		flex-direction: column;
		gap: 14px;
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
