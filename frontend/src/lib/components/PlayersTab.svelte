<script>
	import { Avatar, Combobox, SegmentedControl } from '@viniaraujo68/plinth/components';
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { BOARD_SECTIONS, playerBoards } from '$lib/boards.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { minimumMatchdays } from '$lib/presence.js';
	import { revealPressedOption } from '$lib/scroll.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import PlayerBoards from './PlayerBoards.svelte';
	import PlayerComparisons from './PlayerComparisons.svelte';
	import PlayerRoster from './PlayerRoster.svelte';
	import UnitControl from './UnitControl.svelte';

	/** @typedef {import('$lib/boards.js').BoardSection} BoardSection */
	/** @typedef {BoardSection|'evolution'|'roster'} Section */

	/**
	 * @type {{
	 *   stats: import('$lib/types.js').Stats,
	 *   evolution: import('$lib/types.js').Evolution,
	 *   view: ReturnType<typeof import('$lib/groupView.svelte.js').createGroupView<any>>,
	 *   players: { id: number, name: string, photoUrl: string|null }[],
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let { stats, evolution, view, players, playerHref } = $props();

	/** @type {Section[]} */
	const SECTIONS = [...BOARD_SECTIONS, 'evolution', 'roster'];

	const tracking = getTracking();
	const dayView = getMatchdayTypeView();
	const unit = $derived(visibleUnit(view.unit, dayView.single));

	const boards = $derived(
		playerBoards({
			ranking: stats.ranking,
			coverage: stats.coverage,
			minimum: stats.min_qualifying_matchdays,
			presence: view.presence,
			unit,
			tracking
		})
	);
	const previousBoards = $derived(
		playerBoards({
			ranking: stats.previous_ranking,
			coverage: stats.previous_coverage,
			minimum: minimumMatchdays(stats.total_matchdays - 1, view.presence),
			presence: view.presence,
			unit,
			tracking
		})
	);

	/** @param {Section} id */
	const boardsOf = (id) => boards.filter((board) => board.section === id);

	const sections = $derived(
		SECTIONS.filter(
			(id) =>
				id === 'evolution' ||
				id === 'roster' ||
				boardsOf(id).some((board) => stats.ranking.some(board.listed))
		)
	);

	const focused = $derived(boards.find((board) => board.id === view.focus) ?? null);
	const section = $derived(
		focused?.section ?? sections.find((id) => id === view.section) ?? sections[0]
	);

	/** @param {Section} id */
	const sectionLabel = (id) =>
		t(id === 'scoring' && !tracking.trackAssists ? 'players.section.goals' : `players.section.${id}`);

	const sectionOptions = $derived(sections.map((id) => ({ id, label: sectionLabel(id) })));

	const photos = $derived(new Map(players.map((player) => [player.id, player.photoUrl])));
	/** @param {number} playerId */
	const photoOf = (playerId) => photos.get(playerId) ?? null;

	const searchOptions = $derived(
		[...players]
			.sort((a, b) => a.name.localeCompare(b.name, localeTag()))
			.map((player) => ({ value: String(player.id), label: player.name }))
	);

	/** @param {string|null} id */
	const setFocus = (id) =>
		view.setFocus(id, {
			section: focused && focused.section !== sections[0] ? focused.section : null
		});

	$effect(() => {
		if (view.focus && !focused) untrack(() => view.setFocus(null));
	});
</script>

{#snippet unitControl()}
	<UnitControl />
{/snippet}

{#if stats.ranking.length === 0}
	<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">
		{t('ranking.empty')}
	</div>
{:else}
	<div class="flex flex-col gap-4">
		{#if !focused}
			<div class="top">
				<div class="sections" {@attach revealPressedOption(section)}>
					<SegmentedControl
						options={sectionOptions}
						value={section}
						label={t('players.sections')}
						onchange={(id) => view.setSection(id === sections[0] ? null : id)}
					/>
				</div>
				<Combobox
					options={searchOptions}
					bind:value={() => null, (id) => id && goto(playerHref(Number(id)))}
					placeholder={t('players.openProfile')}
					emptyLabel={t('day.playerNoMatch')}
					aria-label={t('players.openProfile')}
					class="search"
				>
					{#snippet option(item)}
						<span class="found">
							<Avatar name={item.label} src={photoOf(Number(item.value))} size="1.5rem" />
							{item.label}
						</span>
					{/snippet}
				</Combobox>
			</div>
		{/if}
		{#if section === 'evolution'}
			<PlayerComparisons
				{evolution}
				minQualifyingMatchdays={stats.min_qualifying_matchdays}
				unit={view.unit}
			/>
		{:else if section === 'roster'}
			<PlayerRoster ranking={stats.ranking} {photoOf} {playerHref} />
		{:else}
			{#key section}
				<PlayerBoards
					label={sectionLabel(section)}
					backLabel={t('players.backTo', { section: sectionLabel(section) })}
					controls={section === 'scoring' ? unitControl : undefined}
					boards={boardsOf(section)}
					{previousBoards}
					ranking={stats.ranking}
					previousRanking={stats.previous_ranking}
					{playerHref}
					focus={focused?.id ?? null}
					onFocus={setFocus}
				/>
			{/key}
		{/if}
	</div>
{/if}

<style>
	.top {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 10px 16px;
	}
	.sections {
		min-width: 0;
		max-width: 100%;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.sections::-webkit-scrollbar {
		display: none;
	}
	.top :global(.search) {
		flex: 1 1 220px;
		max-width: 320px;
	}
	.found {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	@media (max-width: 640px) {
		.top :global(.search) {
			order: -1;
			flex-basis: 100%;
			max-width: none;
		}
	}
</style>
