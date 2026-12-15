<script>
	import { formatRate } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { minimumMatchdays, shareFor } from '$lib/presence.js';
	import StepSlider from './StepSlider.svelte';

	/**
	 * @type {{
	 *   total: number,
	 *   players: { name: string, matchdays: number }[],
	 *   share: import('$lib/presence.js').Share,
	 *   labelledby: string,
	 *   onpick: (share: import('$lib/presence.js').Share) => void
	 * }}
	 */
	let { total, players, share, labelledby, onpick } = $props();

	const sorted = $derived([...players].sort((a, b) => b.matchdays - a.matchdays));
	const size = $derived(sorted.length > 120 ? 'tiny' : sorted.length > 60 ? 'small' : 'regular');

	/** @param {number} minimum */
	const label = (minimum) => (minimum === 1 ? t('presence.any') : t('common.days', { count: minimum }));
	/** @param {number} minimum */
	const included = (minimum) => sorted.filter((player) => player.matchdays >= minimum).length;
</script>

<StepSlider
	value={minimumMatchdays(total, share)}
	max={total}
	{labelledby}
	valuetext={label}
	oncommit={(minimum) => onpick(shareFor(minimum, total))}
>
	{#snippet above(/** @type {number} */ minimum)}
		<div class="dots" data-size={size} aria-hidden="true">
			{#each sorted as player, index (index)}
				<span
					class="dot"
					class:in={player.matchdays >= minimum}
					title={`${player.name} (${t('common.days', { count: player.matchdays })})`}
				></span>
			{/each}
		</div>
	{/snippet}
	{#snippet below(/** @type {number} */ minimum)}
		<p class="step-summary">
			<span class="step-value">{label(minimum)}</span>
			{#if minimum > 1}
				<span class="step-note">{t('presence.share', { percent: formatRate(minimum / total) })}</span>
			{/if}
		</p>
		<p class="step-note">
			{t('presence.included', {
				count: included(minimum),
				total: t('common.players', { count: sorted.length })
			})}
		</p>
	{/snippet}
</StepSlider>

<style>
	.dots {
		--dot: 12px;
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-bottom: 4px;
	}
	.dots[data-size='small'] {
		--dot: 9px;
		gap: 3px;
	}
	.dots[data-size='tiny'] {
		--dot: 6px;
		gap: 2px;
	}
	.dot {
		width: var(--dot);
		height: var(--dot);
		border-radius: 50%;
		background: color-mix(in oklch, var(--color-base-content) 15%, transparent);
		transition: background-color 120ms;
	}
	.dot.in {
		background: var(--color-primary);
	}
</style>
