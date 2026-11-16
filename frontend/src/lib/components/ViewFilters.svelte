<script>
	import { CUSTOM_PRESET_ID, Listbox, buildRange } from '@viniaraujo68/plinth/components';
	import { tick, untrack } from 'svelte';
	import { page } from '$app/state';
	import {
		DAY_TYPES,
		SINGLE_GAME_UNITS,
		dayTypeParam,
		hasBothDayTypes,
		visibleUnit
	} from '$lib/dayType.js';
	import { replaceParams } from '$lib/groupView.svelte.js';
	import { FILTERS_HEIGHT } from '$lib/scroll.js';
	import { t } from '$lib/i18n.svelte.js';
	import FilterMenu from './FilterMenu.svelte';
	import { DEFAULT_UNIT, parseUnit, unitLabel, unitOptions } from '$lib/metrics.js';
	import {
		periodLabel,
		periodParam,
		periodPresets,
		periodSelection,
		periodUpdates
	} from '$lib/period.js';

	/**
	 * @type {{
	 *   days: import('$lib/types.js').Days,
	 *   mixedDays: boolean,
	 *   narrow?: boolean,
	 *   defaultDayType?: import('$lib/types.js').DayType,
	 *   unit?: boolean,
	 *   unitTitle?: string
	 * }}
	 */
	let {
		days,
		mixedDays,
		narrow = false,
		defaultDayType,
		unit: withUnit = false,
		unitTitle
	} = $props();

	/** @typedef {import('@viniaraujo68/plinth/components').SelectOption} Option */

	const uid = $props.id();
	const REANCHOR_MS = 60_000;

	const params = $derived(page.url.searchParams);
	const period = $derived(periodParam(params));
	const presets = $derived(periodPresets());
	const selection = $derived(periodSelection(period, presets));
	const single = $derived(days.day_type === 'single');
	const unit = $derived(visibleUnit(parseUnit(params.get('per')), single));
	const unitHeading = $derived(unitTitle ?? t('unit.label'));

	const showDayType = $derived(mixedDays || dayTypeParam(params) !== null);
	const dayType = $derived(
		defaultDayType ? (dayTypeParam(params) ?? defaultDayType) : days.day_type
	);

	/** @type {Record<import('$lib/types.js').DayType, number>} */
	const dayCounts = $derived({
		rotation: days.rotation_matchdays,
		single: days.single_game_matchdays,
		all: days.rotation_matchdays + days.single_game_matchdays
	});

	const dayOptions = $derived(DAY_TYPES.map((id) => ({ value: id, label: t(`dayType.${id}`) })));
	const periodOptions = $derived([
		...presets.map((preset) => ({ value: preset.id, label: preset.label })),
		{ value: CUSTOM_PRESET_ID, label: t('stats.periodCustom') }
	]);
	const unitChoices = $derived(
		unitOptions(single ? SINGLE_GAME_UNITS : undefined).map((o) => ({ value: o.id, label: o.label }))
	);

	let dayMenu = $state(/** @type {FilterMenu|undefined} */ (undefined));
	let periodMenu = $state(/** @type {FilterMenu|undefined} */ (undefined));
	let unitMenu = $state(/** @type {FilterMenu|undefined} */ (undefined));
	let fromField = $state(/** @type {HTMLInputElement|undefined} */ (undefined));

	let barHeight = $state(0);

	$effect(() => {
		const root = document.documentElement;
		root.style.setProperty(FILTERS_HEIGHT, `${barHeight}px`);
		return () => root.style.removeProperty(FILTERS_HEIGHT);
	});

	let editing = $state(false);
	let customFrom = $state('');
	let customTo = $state('');

	const showRange = $derived(editing || selection === CUSTOM_PRESET_ID);
	const invalidRange = $derived(customFrom !== '' && customTo !== '' && customFrom > customTo);

	const periodKey = $derived(`${period.from}|${period.to}`);
	let anchored = $state(/** @type {string|null} */ (null));

	let committed = '';

	$effect(() => {
		if (periodKey !== committed) {
			customFrom = untrack(() => period.from);
			customTo = untrack(() => period.to);
		}
		anchored = untrack(() => {
			const current = periodSelection(period, presets);
			return current === CUSTOM_PRESET_ID ? null : current;
		});
	});

	$effect(() => {
		const reanchor = () => {
			const preset = presets.find((p) => p.id === anchored);
			if (!preset || document.hidden) return;
			const range = buildRange(preset, Date.now(), 'date');
			if (range.from !== period.from || range.to !== period.to) replaceParams(periodUpdates(range));
		};
		const timer = setInterval(reanchor, REANCHOR_MS);
		document.addEventListener('visibilitychange', reanchor);
		return () => {
			clearInterval(timer);
			document.removeEventListener('visibilitychange', reanchor);
		};
	});

	/** @param {Option} option */
	function pickDayType(option) {
		dayMenu?.close();
		replaceParams({ day_type: option.value });
	}

	/** @param {Option} option */
	function pickUnit(option) {
		unitMenu?.close();
		replaceParams({ per: option.value === DEFAULT_UNIT ? null : option.value });
	}

	/** @param {Option} option */
	async function pickPeriod(option) {
		periodMenu?.close();
		if (option.value === CUSTOM_PRESET_ID) {
			editing = true;
			await tick();
			fromField?.focus();
			return;
		}
		editing = false;
		const preset = presets.find((p) => p.id === option.value);
		if (preset) replaceParams(periodUpdates(buildRange(preset, Date.now(), 'date')));
	}

	/** @param {string} value */
	function parseDay(value) {
		if (value === '') return '';
		return /^[1-9]\d{3}-\d{2}-\d{2}$/.test(value) ? value : null;
	}

	/** @param {'from'|'to'} side @param {Event & { currentTarget: HTMLInputElement }} event */
	function editCustom(side, event) {
		if (side === 'from') customFrom = event.currentTarget.value;
		else customTo = event.currentTarget.value;
		commitCustom();
	}

	function commitCustom() {
		const from = parseDay(customFrom);
		const to = parseDay(customTo);
		if (from === null || to === null || invalidRange) return;
		if (from === period.from && to === period.to) return;
		committed = `${from}|${to}`;
		replaceParams(periodUpdates({ from, to }));
	}
</script>

<div class="viewfilters" class:narrow bind:offsetHeight={barHeight}>
	{#if showDayType}
		<FilterMenu
			bind:this={dayMenu}
			title={t('dayType.label')}
			value={dayType === 'all' ? t('dayType.allDays') : t(`dayType.${dayType}`)}
		>
			{#snippet children(/** @type {string} */ titleId)}
				<Listbox
					options={dayOptions}
					value={dayType}
					onpick={pickDayType}
					autofocus
					aria-labelledby={titleId}
				>
					{#snippet option(/** @type {Option} */ row)}
						<span class="vf-row">
							<span>{row.label}</span>
							<span class="vf-count">
								{t('common.days', {
									count: dayCounts[/** @type {import('$lib/types.js').DayType} */ (row.value)]
								})}
							</span>
						</span>
						{#if row.value === 'all' && !narrow}
							<span class="vf-note">{t('dayType.hint.all')}</span>
						{/if}
					{/snippet}
				</Listbox>
			{/snippet}
		</FilterMenu>
	{/if}

	<FilterMenu
		bind:this={periodMenu}
		title={t('stats.period')}
		value={periodLabel(period, presets)}
	>
		{#snippet children(/** @type {string} */ titleId)}
			<Listbox
				options={periodOptions}
				value={editing ? CUSTOM_PRESET_ID : selection}
				onpick={pickPeriod}
				autofocus
				aria-labelledby={titleId}
			/>
		{/snippet}
	</FilterMenu>

	{#if withUnit}
		<FilterMenu
			bind:this={unitMenu}
			title={unitHeading}
			value={unitLabel(unit)}
		>
			{#snippet children(/** @type {string} */ titleId)}
				<Listbox
					options={unitChoices}
					value={unit}
					onpick={pickUnit}
					autofocus
					aria-labelledby={titleId}
				/>
			{/snippet}
		</FilterMenu>
	{/if}
</div>

{#if showRange}
	<div class="vf-range" class:narrow role="group" aria-label={t('stats.period')}>
		<label class="vf-field">
			<span>{t('filters.from')}</span>
			<input
				bind:this={fromField}
				value={customFrom}
				class="input"
				class:input-error={invalidRange}
				type="date"
				max={customTo || undefined}
				aria-invalid={invalidRange}
				aria-describedby={invalidRange ? `${uid}-invalid` : undefined}
				oninput={(event) => editCustom('from', event)}
			/>
		</label>
		<label class="vf-field">
			<span>{t('filters.to')}</span>
			<input
				value={customTo}
				class="input"
				class:input-error={invalidRange}
				type="date"
				min={customFrom || undefined}
				aria-invalid={invalidRange}
				aria-describedby={invalidRange ? `${uid}-invalid` : undefined}
				oninput={(event) => editCustom('to', event)}
			/>
		</label>
		{#if invalidRange}
			<p id={`${uid}-invalid`} class="vf-error" role="alert">{t('filters.invalidRange')}</p>
		{/if}
	</div>
{/if}

{#if !narrow && dayType === 'all' && hasBothDayTypes(days)}
	<p class="vf-hint">{t('dayType.hint.all')}</p>
{/if}

<style>
	.viewfilters {
		position: sticky;
		top: calc(4rem + 1px);
		z-index: 30;
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 8px;
		margin: -16px 0 16px;
		padding-block: 6px;
		background-color: var(--color-base-100);
	}
	@media (max-width: 380px) {
		.viewfilters {
			column-gap: 6px;
		}
	}
	.viewfilters.narrow,
	.vf-range.narrow {
		max-width: var(--form-width);
		margin-inline: auto;
	}
	.vf-row {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 12px;
	}
	.vf-count {
		color: var(--ink-muted);
		font-size: 0.78rem;
		font-variant-numeric: tabular-nums;
	}
	.vf-hint {
		margin: -10px 0 16px;
		color: var(--ink-muted);
		font-size: 0.78rem;
		line-height: 1.4;
	}
	.vf-note {
		display: block;
		margin-top: 2px;
		color: var(--ink-muted);
		font-size: 0.72rem;
		line-height: 1.35;
	}
	.vf-range {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 12px;
		margin: -8px 0 16px;
	}
	.vf-field {
		display: flex;
		min-width: 0;
		max-width: 15rem;
		flex: 1 1 9rem;
		align-items: center;
		gap: 6px;
		color: var(--ink-muted);
		font-size: 0.78rem;
	}
	.vf-field input {
		width: 100%;
		min-width: 0;
		height: 2.5rem;
		font-size: 0.85rem;
	}
	.vf-error {
		flex-basis: 100%;
		color: var(--color-error);
		font-size: 0.8rem;
	}
</style>
