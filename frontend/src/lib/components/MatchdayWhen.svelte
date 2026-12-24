<script>
	import { SegmentedControl, Select } from '@viniaraujo68/plinth/components';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { formatMatchdayDate } from '$lib/format.svelte.js';
	import { post, errorMessage } from '$lib/http.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { MIN_DATE } from '$lib/matchdayEditor.svelte.js';
	import { trackingLevelOptions } from '$lib/tracking.svelte.js';

	/**
	 * @type {{
	 *   editor: import('$lib/matchdayEditor.svelte.js').MatchdayEditor,
	 *   groupId: number|string,
	 *   initialVenues: import('$lib/types.js').Named[]
	 * }}
	 */
	let { editor, groupId, initialVenues } = $props();

	// svelte-ignore state_referenced_locally
	let venues = $state([...initialVenues]);
	let newVenue = $state('');
	let addingVenue = $state(false);
	let showNewVenue = $state(false);

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const venueOptions = $derived(venues.map((v) => ({ value: String(v.id), label: v.name })));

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

	/** @param {KeyboardEvent} ev */
	function addVenueOnEnter(ev) {
		if (ev.key === 'Enter' && newVenue.trim() && !addingVenue) addVenue();
	}
</script>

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

<style>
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
	.mwarn {
		font-size: 0.76rem;
		color: var(--color-error);
	}
</style>
