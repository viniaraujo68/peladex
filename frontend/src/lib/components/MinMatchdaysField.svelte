<script module>
	export const MIN_MATCHDAYS_LIMIT = 50;

	/** @param {string|number|null|undefined} value @param {number} fallback */
	export function clampMinMatchdays(value, fallback) {
		const number = Math.trunc(Number(value));
		if (value === null || value === undefined || value === '' || !Number.isFinite(number)) {
			return fallback;
		}
		return Math.min(Math.max(number, 1), MIN_MATCHDAYS_LIMIT);
	}
</script>

<script>
	import { t } from '$lib/i18n.svelte.js';
	import FilterMenu from './FilterMenu.svelte';
	import StepSlider from './StepSlider.svelte';

	/**
	 * @type {{
	 *   value: number,
	 *   counts: number[],
	 *   noun: 'pairs'|'rivalries'|'partners'|'opponents',
	 *   onchange: (value: number) => void
	 * }}
	 */
	let { value, counts, noun, onchange } = $props();

	const total = $derived(counts.reduce((sum, count) => sum + count, 0));
	const max = $derived(Math.min(MIN_MATCHDAYS_LIMIT, Math.max(2, value, counts.length)));

	/** @param {number} minimum */
	const label = (minimum) => t('common.days', { count: minimum });
	/** @param {number} minimum */
	const shown = (minimum) => counts.slice(minimum - 1).reduce((sum, count) => sum + count, 0);
</script>

<FilterMenu title={t('player.minMatchdays')} value={t('presence.minimum', { count: value })}>
	{#snippet children(/** @type {string} */ titleId)}
		<StepSlider
			{value}
			{max}
			labelledby={titleId}
			valuetext={label}
			oncommit={(minimum) => minimum !== value && onchange(minimum)}
		>
			{#snippet below(/** @type {number} */ minimum)}
				<p class="step-summary">
					<span class="step-value">{label(minimum)}</span>
					<span class="step-note">
						{t('minimum.of', {
							count: shown(minimum),
							total: t(`minimum.noun.${noun}`, { count: total })
						})}
					</span>
				</p>
			{/snippet}
		</StepSlider>
	{/snippet}
</FilterMenu>
