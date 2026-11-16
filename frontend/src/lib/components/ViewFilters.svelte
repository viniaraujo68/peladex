<script>
	import { CUSTOM_PRESET_ID, Dropdown, Listbox, buildRange } from '@viniaraujo68/plinth/components';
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
	import { t } from '$lib/i18n.svelte.js';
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
	 *   unit?: boolean,
	 *   unitTitle?: string
	 * }}
	 */
	let { days, unit: withUnit = false, unitTitle } = $props();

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

	const showDayType = $derived(
		hasBothDayTypes(days) || dayTypeParam(params) !== null || selection !== 'all'
	);
	const defaultDayType = $derived(days.rotation_matchdays > 0 ? 'rotation' : 'all');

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

	let dayMenu = $state(/** @type {Dropdown|undefined} */ (undefined));
	let periodMenu = $state(/** @type {Dropdown|undefined} */ (undefined));
	let unitMenu = $state(/** @type {Dropdown|undefined} */ (undefined));
	let periodOpen = $state(false);
	let fromField = $state(/** @type {HTMLInputElement|undefined} */ (undefined));

	let barHeight = $state(0);

	$effect(() => {
		const root = document.documentElement;
		root.style.setProperty('--view-filters-height', `${barHeight}px`);
		return () => root.style.removeProperty('--view-filters-height');
	});

	let custom = $state(false);
	let customFrom = $state('');
	let customTo = $state('');

	const showFields = $derived(custom || selection === CUSTOM_PRESET_ID);
	const invalidRange = $derived(customFrom !== '' && customTo !== '' && customFrom > customTo);

	const periodKey = $derived(`${period.from}|${period.to}`);
	let anchored = $state(/** @type {string|null} */ (null));

	$effect(() => {
		void periodKey;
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

	$effect(() => {
		if (!periodOpen) return;
		custom = false;
		customFrom = untrack(() => period.from);
		customTo = untrack(() => period.to);
	});

	/** @param {() => Dropdown|undefined} getMenu */
	function closeOnTabOut(getMenu) {
		/** @param {HTMLElement} node */
		return (node) => {
			/** @param {KeyboardEvent} event */
			const onKeydown = (event) => {
				if (event.key !== 'Tab') return;
				setTimeout(() => {
					const panel = node.querySelector('.vf-panel');
					if (panel?.matches(':popover-open') && !panel.contains(document.activeElement)) {
						getMenu()?.close();
					}
				});
			};
			node.addEventListener('keydown', onKeydown);
			return () => node.removeEventListener('keydown', onKeydown);
		};
	}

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
		if (option.value === CUSTOM_PRESET_ID) {
			custom = true;
			await tick();
			fromField?.focus();
			return;
		}
		const preset = presets.find((p) => p.id === option.value);
		periodMenu?.close();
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
		replaceParams(periodUpdates({ from, to }));
	}
</script>

{#snippet trigger(/** @type {string} */ value)}
	<span class="vf-value">{value}</span>
	<span class="vf-caret" aria-hidden="true">▾</span>
{/snippet}

{#snippet menuTitle(/** @type {string} */ id, /** @type {string} */ text)}
	<p {id} class="vf-title">{text}</p>
{/snippet}

<div class="viewfilters" bind:offsetHeight={barHeight}>
	{#if showDayType}
		<span class="vf-menu" {@attach closeOnTabOut(() => dayMenu)}>
			<Dropdown
				bind:this={dayMenu}
				class="vf-trigger"
				aria-haspopup="listbox"
				data-active={days.day_type !== defaultDayType || undefined}
				aria-label={t('filters.menu', {
					label: t('dayType.label'),
					value: t(`dayType.${days.day_type}`)
				})}
				panelClass="vf-panel rounded-box border border-base-content/10 bg-base-100 p-2 shadow-lg"
			>
				{@render trigger(t(`dayType.${days.day_type}`))}
				{#snippet content()}
					{@render menuTitle(`${uid}-day`, t('dayType.label'))}
					<Listbox
						options={dayOptions}
						value={days.day_type}
						onpick={pickDayType}
						autofocus
						aria-labelledby={`${uid}-day`}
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
							{#if row.value === 'all'}
								<span class="vf-note">{t('dayType.hint.all')}</span>
							{/if}
						{/snippet}
					</Listbox>
				{/snippet}
			</Dropdown>
		</span>
	{/if}

	<span class="vf-menu" {@attach closeOnTabOut(() => periodMenu)}>
		<Dropdown
			bind:this={periodMenu}
			bind:expanded={periodOpen}
			class="vf-trigger"
			aria-haspopup="listbox"
			data-active={selection !== 'all' || undefined}
			aria-label={t('filters.menu', { label: t('stats.period'), value: periodLabel(period, presets) })}
			panelClass="vf-panel rounded-box border border-base-content/10 bg-base-100 p-2 shadow-lg"
		>
			{@render trigger(periodLabel(period, presets))}
			{#snippet content()}
				{@render menuTitle(`${uid}-period`, t('stats.period'))}
				<Listbox
					options={periodOptions}
					value={custom ? CUSTOM_PRESET_ID : selection}
					onpick={pickPeriod}
					autofocus
					aria-labelledby={`${uid}-period`}
				/>
				{#if showFields}
					<div class="vf-fields">
						<label class="vf-field">
							<span>{t('filters.from')}</span>
							<input
								bind:this={fromField}
								value={customFrom}
								class="input input-sm"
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
								class="input input-sm"
								class:input-error={invalidRange}
								type="date"
								min={customFrom || undefined}
								aria-invalid={invalidRange}
								aria-describedby={invalidRange ? `${uid}-invalid` : undefined}
								oninput={(event) => editCustom('to', event)}
							/>
						</label>
						{#if invalidRange}
							<p
								id={`${uid}-invalid`}
								class="vf-error"
								role="alert"
								{@attach (node) => node.scrollIntoView({ block: 'nearest' })}
							>
								{t('filters.invalidRange')}
							</p>
						{/if}
					</div>
				{/if}
			{/snippet}
		</Dropdown>
	</span>

	{#if withUnit}
		<span class="vf-menu" {@attach closeOnTabOut(() => unitMenu)}>
			<Dropdown
				bind:this={unitMenu}
				class="vf-trigger"
				aria-haspopup="listbox"
				data-active={unit !== DEFAULT_UNIT || undefined}
				aria-label={t('filters.menu', { label: unitHeading, value: unitLabel(unit) })}
				panelClass="vf-panel rounded-box border border-base-content/10 bg-base-100 p-2 shadow-lg"
			>
				{@render trigger(unitLabel(unit))}
				{#snippet content()}
					{@render menuTitle(`${uid}-unit`, unitHeading)}
					<Listbox
						options={unitChoices}
						value={unit}
						onpick={pickUnit}
						autofocus
						aria-labelledby={`${uid}-unit`}
					/>
				{/snippet}
			</Dropdown>
		</span>
	{/if}
</div>

{#if days.day_type === 'all' && hasBothDayTypes(days)}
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
		border-bottom: 1px solid color-mix(in oklch, var(--color-base-content) 10%, transparent);
		background-color: var(--color-base-100);
	}
	.viewfilters :global(.vf-trigger) {
		display: inline-flex;
		flex: none;
		height: 36px;
		align-items: center;
		gap: 6px;
		padding: 0 10px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
		background: var(--color-base-100);
		color: var(--color-base-content);
		font-size: 0.85rem;
		font-weight: 500;
		cursor: pointer;
	}
	.viewfilters :global(.vf-trigger:hover) {
		border-color: color-mix(in oklch, var(--color-base-content) 32%, transparent);
	}
	.viewfilters :global(.vf-trigger:focus-visible) {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
	.viewfilters :global(.vf-trigger[data-active]) {
		border-color: color-mix(in oklch, var(--color-primary) 45%, transparent);
		background: color-mix(in oklch, var(--color-primary) 10%, var(--color-base-100));
		color: var(--ink-primary);
	}
	.vf-menu {
		display: contents;
	}
	.vf-value {
		white-space: nowrap;
	}
	.vf-caret {
		flex: none;
		font-size: 0.7em;
		opacity: 0.6;
	}
	:global(div.vf-panel[popover]) {
		position-try: most-height top;
	}
	:global(.vf-panel [role='listbox']) {
		max-height: none;
	}
	:global(.vf-panel [role='option']) {
		min-height: 2.625rem;
	}
	:global(.vf-panel) {
		width: min(18rem, calc(100vw - 1rem));
		max-height: calc(100% - 0.5rem);
		margin-block: 0.25rem;
		overflow-y: auto;
		overscroll-behavior: contain;
	}
	.vf-title {
		padding: 2px 12px 0;
		line-height: 1.4;
		color: var(--ink-muted);
		font-size: 0.72rem;
		font-weight: 600;
		letter-spacing: 0.04em;
		text-transform: uppercase;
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
	.vf-fields {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 8px;
		padding: 6px 4px 4px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 10%, transparent);
	}
	.vf-field {
		display: flex;
		min-width: 0;
		flex-direction: column;
		gap: 4px;
		font-size: 0.75rem;
		color: var(--ink-muted);
	}
	.vf-field input {
		width: 100%;
		min-width: 0;
		height: 2.5rem;
		font-size: 0.85rem;
	}
	.vf-error {
		grid-column: 1 / -1;
		color: var(--color-error);
		font-size: 0.8rem;
	}
</style>
