<script>
	import { onMount, tick } from 'svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { Combobox, SegmentedControl, Select } from '@viniaraujo68/plinth/components';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { formatMatchdayDate } from '$lib/format.svelte.js';
	import { post, errorMessage } from '$lib/http.js';
	import { registerLeaveGuard } from '$lib/leaveGuard.js';
	import { auth } from '$lib/stores/auth.svelte.js';
	import { i18n, localeTag, t, teamName } from '$lib/i18n.svelte.js';
	import { GOALKEEPER } from '$lib/goalkeepers.js';
	import { trackingLevelOptions } from '$lib/tracking.svelte.js';
	import { nextMatch } from '$lib/rotation.js';
	import { createFormDraft, draftDate, draftKey } from '$lib/formDraft.svelte.js';
	import { MAX_TEAMS, MIN_DATE, createMatchdayEditor } from '$lib/matchdayEditor.svelte.js';
	import Icon from './Icon.svelte';
	import MatchEditor from './MatchEditor.svelte';
	import MatchdayKeepers from './MatchdayKeepers.svelte';
	import MatchdayTeams from './MatchdayTeams.svelte';
	import SaveBar from './SaveBar.svelte';
	import TeamCrest from './TeamCrest.svelte';
	import TeamPicker from './TeamPicker.svelte';

	/**
	 * @type {{
	 *   groupId: number|string,
	 *   catalogs: { players: import('$lib/types.js').Player[], venues: import('$lib/types.js').Named[] },
	 *   matchday?: import('$lib/types.js').Matchday|null,
	 *   lastMatchday?: import('$lib/types.js').Matchday|null,
	 *   existingDays?: { id: number, date: string }[],
	 *   editing?: boolean,
	 *   saving?: boolean,
	 *   defaultTrackingLevel?: import('$lib/types.js').TrackingLevel,
	 *   defaultVenueId?: number|null,
	 *   onsubmit: (payload: import('$lib/types.js').MatchdayPayload) => unknown,
	 *   oncancel: () => void
	 * }}
	 */
	let {
		groupId,
		catalogs,
		matchday = null,
		lastMatchday = null,
		existingDays = [],
		editing = false,
		saving = false,
		defaultTrackingLevel = 'scorers',
		defaultVenueId = null,
		onsubmit,
		oncancel
	} = $props();

	const MAX_NOTES_LENGTH = 2000;

	/** @typedef {import('$lib/matchdayEditor.svelte.js').TeamDraft} TeamDraft */
	/** @typedef {import('$lib/matchDraft.js').GoalDraft} GoalDraft */
	/** @typedef {import('$lib/matchDraft.js').MatchDraft} MatchDraft */
	/** @typedef {import('$lib/matchDraft.js').LineupChangeDraft} LineupChangeDraft */

	const editor = createMatchdayEditor({
		get catalogs() {
			return catalogs;
		},
		get matchday() {
			return matchday;
		},
		get lastMatchday() {
			return lastMatchday;
		},
		get existingDays() {
			return existingDays;
		},
		get defaultTrackingLevel() {
			return defaultTrackingLevel;
		},
		get defaultVenueId() {
			return defaultVenueId;
		}
	});

	// svelte-ignore state_referenced_locally
	let venues = $state([...catalogs.venues]);
	let newVenue = $state('');
	let addingVenue = $state(false);
	let showNewVenue = $state(false);

	let query = $state('');
	let addingPlayer = $state(false);
	let keeperQuery = $state('');

	let formError = $state('');
	let submitting = $state(false);

	const upcoming = $derived(nextMatch(editor.teams.length, editor.matches));
	const upcomingPairs = $derived(
		upcoming
			? upcoming.stayers.flatMap((home) => upcoming.challengers.map((away) => ({ home, away })))
			: []
	);

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const venueOptions = $derived(venues.map((v) => ({ value: String(v.id), label: v.name })));

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const mvpOptions = $derived(
		[...editor.playingIds]
			.map((id) => ({ value: String(id), label: editor.nameById.get(id) ?? '?' }))
			.sort((a, b) => a.label.localeCompare(b.label, localeTag()))
	);

	/** @param {number} index */
	function pickerTeam(index) {
		return { name: editor.teamLabel(index), color: editor.teams[index]?.color ?? '' };
	}

	/** @param {string} value */
	function pickDate(value) {
		editor.date = value;
		editor.showDateInput = false;
	}

	const dateChoice = $derived(
		editor.showDateInput
			? 'other'
			: editor.date === editor.today
				? 'today'
				: editor.date === editor.yesterday
					? 'yesterday'
					: 'other'
	);

	/** @param {string} choice */
	function pickDateChoice(choice) {
		if (choice === 'today') pickDate(editor.today);
		else if (choice === 'yesterday') pickDate(editor.yesterday);
		else editor.showDateInput = true;
	}

	/** @param {number} home @param {number} away */
	async function addMatch(home, away) {
		editor.addMatch(home, away);
		await tick();
		document
			.getElementById(`match-${editor.matches.length - 1}`)
			?.scrollIntoView({ behavior: 'smooth', block: 'start' });
	}

	/** @param {string} typed @param {(created: import('$lib/types.js').Player) => void} use */
	async function createPlayer(typed, use) {
		const name = typed.trim();
		if (!name || addingPlayer) return;
		addingPlayer = true;
		try {
			const created = await post(`/groups/${groupId}/players`, { name });
			editor.players = [...editor.players, created].sort((a, b) =>
				a.name.localeCompare(b.name, localeTag())
			);
			use(created);
		} catch (e) {
			toast.error(errorMessage(e));
		} finally {
			addingPlayer = false;
		}
	}

	function addPlayer() {
		return createPlayer(query, (created) => {
			query = '';
			if (!editor.assigned.has(created.id)) editor.togglePlayer(created.id);
		});
	}

	function addKeeperPlayer() {
		return createPlayer(keeperQuery, (created) => {
			keeperQuery = '';
			if (!editor.keeperIds.includes(created.id)) editor.toggleKeeper(created.id);
		});
	}

	async function addVenue() {
		const name = newVenue.trim();
		if (!name) return;
		addingVenue = true;
		try {
			const created = await post(`/groups/${groupId}/venues`, { name });
			venues = [...venues, created].sort((a, b) => a.name.localeCompare(b.name, localeTag()));
			editor.venueId = String(created.id);
			newVenue = '';
			showNewVenue = false;
		} catch (e) {
			toast.error(errorMessage(e));
		} finally {
			addingVenue = false;
		}
	}

	// svelte-ignore state_referenced_locally
	const draft = createFormDraft(draftKey(groupId, editing ? matchday?.id : null));

	const stateJson = $derived(JSON.stringify(editor.formState()));
	let pristineJson = $state(JSON.stringify(editor.formState()));
	let formLocale = i18n.locale;

	$effect(() => {
		const locale = i18n.locale;
		if (locale === formLocale) return;
		formLocale = locale;
		if (editing) return;
		editor.teams = editor.teams.map((team) => ({ ...team, name: teamName(team.name) }));
		const pristine = JSON.parse(pristineJson);
		pristine.teams = pristine.teams.map((/** @type {TeamDraft} */ team) => ({
			...team,
			name: teamName(team.name)
		}));
		pristineJson = JSON.stringify(pristine);
	});
	const dirty = $derived(stateJson !== pristineJson);

	const restoreDraft = () => editor.applyDraft(draft.take(editor.date));

	let leaveConfirmed = false;

	$effect(() => {
		const json = stateJson;
		if (!dirty || submitting || draft.elsewhere) return;
		const timer = setTimeout(() => {
			if (!leaveConfirmed) draft.save(json);
		}, 500);
		return () => clearTimeout(timer);
	});

	function discardDraft() {
		draft.discard();
		if (dirty) draft.save(stateJson);
	}

	async function confirmDiscard() {
		if (leaveConfirmed || !dirty || submitting) return true;
		const leave = await confirm({
			title: t('day.leaveTitle'),
			description: t('day.leaveBody'),
			confirmLabel: t('day.leaveAction'),
			danger: true
		});
		if (!leave) return false;
		leaveConfirmed = true;
		draft.clear();
		return true;
	}

	onMount(() => registerLeaveGuard(confirmDiscard));

	/** @param {import('@sveltejs/kit').BeforeNavigate} nav */
	async function confirmLeave(nav) {
		if (!(await confirmDiscard())) return;
		if (nav.type === 'popstate' && nav.delta) history.go(nav.delta);
		else if (nav.to) await goto(nav.to.url);
	}

	beforeNavigate((nav) => {
		if (leaveConfirmed || !dirty || nav.willUnload) return;
		if (auth.sessionEnded) {
			draft.save(stateJson);
			return;
		}
		if (submitting) return;
		nav.cancel();
		void confirmLeave(nav);
	});

	function onPageHide() {
		if (dirty && !submitting && !leaveConfirmed) draft.save(stateJson);
	}

	function onVisibilityChange() {
		if (document.visibilityState === 'visible') editor.refreshNow();
	}

	/** @param {KeyboardEvent} ev */
	function addVenueOnEnter(ev) {
		if (ev.key === 'Enter' && newVenue.trim() && !addingVenue) addVenue();
	}

	async function save() {
		formError = '';
		if (!editor.canSave) {
			formError = editor.problems[0] ?? t('day.needMatch');
			return;
		}
		draft.save(stateJson);
		submitting = true;
		const ok = await onsubmit(editor.payload());
		if (ok === false) {
			submitting = false;
			return;
		}
		draft.clear();
	}
</script>

<svelte:window onpagehide={onPageHide} onfocus={editor.refreshNow} onstorage={draft.watch} />

<svelte:document onvisibilitychange={onVisibilityChange} />

<form class="sheet" onsubmit={(ev) => ev.preventDefault()}>
	{#if draft.prompt}
		<div class="alert alert-soft alert-warning draft">
			<span>{t('day.draftFound', { date: draftDate(draft.prompt.savedAt) })}</span>
			<span class="flex items-center gap-2">
				<button type="button" class="btn btn-sm" onclick={restoreDraft}>
					{t('day.draftRestore')}
				</button>
				<button type="button" class="btn btn-sm" onclick={discardDraft}>
					{t('day.draftDiscard')}
				</button>
			</span>
		</div>
	{/if}
	{#if draft.elsewhere}
		<div class="alert alert-soft alert-warning draft">
			<span>{t('day.draftElsewhere')}</span>
			<button type="button" class="btn btn-sm" onclick={() => draft.claim(stateJson)}>
				{t('day.draftClaim')}
			</button>
		</div>
	{/if}

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="when-where">
			<div class="block">
				<span class="blabel" id="date-label">{t('day.date')}</span>
				<SegmentedControl
					options={[
						{ id: 'today', label: t('day.today') },
						{ id: 'yesterday', label: t('day.yesterday') },
						{ id: 'other', label: t('day.otherDate') }
					]}
					value={dateChoice}
					label={t('day.date')}
					onchange={pickDateChoice}
				/>
				{#if editor.showDateInput}
					<input
						class="input mt-2 w-full"
						type="date"
						aria-label={t('day.date')}
						min={MIN_DATE}
						max={editor.maxDate}
						bind:value={editor.date}
						required
					/>
				{/if}
				{#if editor.sameDay}
					<p class="mwarn">
						{t('day.dateTaken', { date: formatMatchdayDate(editor.sameDay.date) })}
						<a class="link" href={`/groups/${groupId}/matchdays/new?edit=${editor.sameDay.id}`}>
							{t('day.editSameDay')}
						</a>
					</p>
				{:else if !editor.dateInRange}
					<p class="mwarn">{t('day.dateOutOfRange')}</p>
				{/if}
			</div>

			<div class="block">
				<span class="blabel" id="venue-label">{t('day.venue')}</span>
				<div class="venue-row">
					<Select
						options={venueOptions}
						bind:value={() => editor.venueId, (value) => (editor.venueId = value ?? '')}
						placeholder={t('day.noVenue')}
						clearable={editor.venueId !== ''}
						clearLabel={t('common.remove')}
						aria-labelledby="venue-label"
						class="min-w-0 flex-1"
					/>
					<button type="button" class="btn btn-sm" onclick={() => (showNewVenue = !showNewVenue)}>
						{t('day.addVenue')}
					</button>
				</div>
				{#if showNewVenue}
					<div class="venue-row mt-2">
						<input
							class="input min-w-0 flex-1"
							placeholder={t('day.venuePlaceholder')}
							bind:value={newVenue}
							onkeydown={addVenueOnEnter}
						/>
						<button
							type="button"
							class="btn btn-sm btn-primary"
							disabled={addingVenue || !newVenue.trim()}
							onclick={addVenue}
						>
							{t('common.add')}
						</button>
					</div>
				{/if}
			</div>
		</div>

		<div class="block">
			<span class="blabel">{t('tracking.label')}</span>
			<SegmentedControl
				options={trackingLevelOptions()}
				value={editor.trackingLevel}
				label={t('tracking.label')}
				onchange={(level) =>
					(editor.trackingLevel = /** @type {import('$lib/types.js').TrackingLevel} */ (level))}
			/>
		</div>
	</section>

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="sec-head">
			<h2 class="stitle">{t('day.teams')}</h2>
			{#if !editor.picker}
				<span class="flex items-center gap-2">
					{#if !editing}
						<button
							type="button"
							class="btn btn-sm btn-soft btn-primary"
							disabled={!!draft.prompt}
							onclick={editor.openPicker}
						>
							{t('picker.open')}
						</button>
					{/if}
					<button
						type="button"
						class="btn btn-sm"
						disabled={editor.teams.length >= MAX_TEAMS}
						onclick={editor.addTeam}
					>
						{t('day.addTeam')}
					</button>
				</span>
			{/if}
		</div>

		{#if editor.picker}
			<TeamPicker
				bind:picker={editor.picker}
				{groupId}
				players={editor.rosterPlayers}
				teamCount={editor.teams.length}
				teamLook={pickerTeam}
				onapply={editor.applyPicked}
				oncancel={() => (editor.picker = null)}
			/>
		{:else}
			<MatchdayTeams {editor} bind:query creating={addingPlayer} oncreate={addPlayer} />
			<MatchdayKeepers
				{editor}
				bind:query={keeperQuery}
				creating={addingPlayer}
				oncreate={addKeeperPlayer}
			/>
		{/if}
	</section>

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<h2 class="stitle">{t('day.matches')}</h2>

		{#each editor.matches as match, index (index)}
			{#if !editor.isOpen(index)}
				<button
					type="button"
					id="match-{index}"
					class="mfold"
					class:warn={editor.mismatched(match)}
					aria-expanded="false"
					aria-label={t('day.expandMatch', { n: index + 1 })}
					onclick={() => editor.toggleMatch(index)}
				>
					<span class="mnum">{index + 1}</span>
					<span class="fteam home">
						<span class="fname">{editor.teamLabel(match.home)}</span>
						<TeamCrest
							name={editor.teamLabel(match.home)}
							color={editor.teams[match.home]?.color}
						/>
					</span>
					<span class="fscore">{match.homeScore} x {match.awayScore}</span>
					<span class="fteam away">
						<TeamCrest
							name={editor.teamLabel(match.away)}
							color={editor.teams[match.away]?.color}
						/>
						<span class="fname">{editor.teamLabel(match.away)}</span>
					</span>
					<span class="fend">
						{#if match.lineupChanges.some((c) => c.kind !== GOALKEEPER)}
							<span class="fchanges" title={t('day.lineupChanged')}>
								<Icon name="players" class="size-4" />
							</span>
						{/if}
						{#if editor.mismatched(match)}
							<Icon name="warning" class="size-4 text-[var(--ink-warning)]" />
						{/if}
						<Icon name="chevron" class="size-3" />
					</span>
				</button>
			{:else}
				<MatchEditor {editor} {match} {index} />
			{/if}
		{/each}

		{#snippet pairLabel(/** @type {number} */ home, /** @type {number} */ away)}
			<span class="nextpair">
				<TeamCrest name={editor.teamLabel(home)} color={editor.teams[home]?.color} />
				{editor.teamLabel(home)}
				<span class="xsep">x</span>
				{editor.teamLabel(away)}
				<TeamCrest name={editor.teamLabel(away)} color={editor.teams[away]?.color} />
			</span>
		{/snippet}

		{#if upcomingPairs.length}
			<div class="nextmatch">
				{#if upcomingPairs.length > 1}
					<p class="nextq">{t('day.nextMatchChoice')}</p>
					<div class="nextchoices">
						{#each upcomingPairs as pair (`${pair.home}-${pair.away}`)}
							<button
								type="button"
								class="btn btn-soft btn-primary"
								onclick={() => addMatch(pair.home, pair.away)}
							>
								{@render pairLabel(pair.home, pair.away)}
							</button>
						{/each}
					</div>
				{:else}
					{@const pair = upcomingPairs[0]}
					<button
						type="button"
						class="btn btn-soft btn-primary nextbtn"
						onclick={() => addMatch(pair.home, pair.away)}
					>
						<Icon name="plus" class="size-4" />
						<span>{editor.matches.length ? t('day.nextMatch') : t('day.firstMatch')}</span>
						{@render pairLabel(pair.home, pair.away)}
					</button>
				{/if}
			</div>
		{/if}
	</section>

	<section class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="block">
			<span class="blabel" id="mvp-label">{t('day.mvp')}</span>
			<Combobox
				options={mvpOptions}
				bind:value={
					() => (editor.mvpPlaying ? editor.mvpId : null),
					(value) => (editor.mvpId = value ?? '')
				}
				placeholder={t('day.mvpSearch')}
				emptyLabel={t('day.mvpNoMatch')}
				clearable={editor.mvpPlaying}
				clearLabel={t('common.remove')}
				aria-labelledby="mvp-label"
				class="w-full"
			/>
		</div>

		<div class="block">
			<label class="blabel" for="notes">{t('day.notes')}</label>
			<textarea
				id="notes"
				class="textarea w-full"
				rows="2"
				maxlength={MAX_NOTES_LENGTH}
				bind:value={editor.notes}
			></textarea>
		</div>
	</section>

	<SaveBar>
		{#snippet status()}
			{#if editor.problems.length}
				<span class="text-error">{editor.problems[0]}</span>
			{:else if !editor.matches.length}
				<span class="text-base-content/65">{t('day.needMatch')}</span>
			{:else if editor.mismatchCount > 0}
				<span class="text-[var(--ink-warning)]">{t('day.goalMismatch')}</span>
			{:else}
				<span class="text-base-content/65">
					{t('day.matchCount', { count: editor.matches.length })}
				</span>
			{/if}
		{/snippet}
		<button type="button" class="btn" onclick={oncancel}>{t('common.cancel')}</button>
		<button
			type="button"
			class="btn btn-primary"
			disabled={saving || submitting || !editor.canSave}
			onclick={save}
		>
			{saving || submitting ? t('day.saving') : t('day.save')}
		</button>
	</SaveBar>

	{#if formError}
		<div class="alert alert-soft alert-error">{formError}</div>
	{/if}
</form>

<style>
	.sheet {
		display: flex;
		flex-direction: column;
		gap: 16px;
		padding-bottom: 96px;
	}
	.draft {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.sec-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.stitle {
		font-size: 0.78rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.when-where {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
		gap: 16px;
	}
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.venue-row {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.mfold.warn {
		border-color: color-mix(in oklch, var(--color-warning) 55%, transparent);
	}
	.mfold {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto minmax(0, 1fr) auto;
		align-items: center;
		gap: 8px;
		width: 100%;
		min-height: 44px;
		padding: 6px 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-base-content) 3%, transparent);
		color: var(--color-base-content);
		font: inherit;
		font-size: 0.84rem;
		text-align: left;
		cursor: pointer;
	}
	.mfold:hover {
		border-color: var(--color-primary);
	}
	.mnum {
		min-width: 1.6em;
		color: var(--ink-muted);
		font-size: 0.72rem;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}
	.fteam {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
	}
	.fteam.home {
		justify-content: flex-end;
	}
	.fname {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.fscore {
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.fend {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		color: var(--ink-muted);
	}
	.nextmatch {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.nextbtn {
		justify-content: flex-start;
		flex-wrap: wrap;
		height: auto;
		min-height: 48px;
		padding-block: 8px;
		gap: 8px;
	}
	.nextpair {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-weight: 700;
	}
	.nextq {
		font-size: 0.86rem;
		font-weight: 600;
	}
	.nextchoices {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	.nextchoices :global(.btn) {
		flex: 1 1 140px;
	}
	.xsep {
		color: var(--ink-muted);
		font-size: 0.8rem;
	}
	.mwarn {
		font-size: 0.76rem;
		color: var(--color-error);
	}
	.fchanges {
		display: inline-flex;
	}
	.sheet > :global(.savebar) {
		margin-bottom: -96px;
	}
</style>
