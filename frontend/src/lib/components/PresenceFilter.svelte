<script>
	import { formatRate } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { minimumMatchdays, shareFor } from '$lib/presence.js';

	/**
	 * @type {{
	 *   total: number,
	 *   attendance: number[],
	 *   share: import('$lib/presence.js').Share,
	 *   labelledby: string,
	 *   onpick: (share: import('$lib/presence.js').Share) => void
	 * }}
	 */
	let { total, attendance, share, labelledby, onpick } = $props();

	const committed = $derived(minimumMatchdays(total, share));
	let draft = $state(/** @type {{ from: number, value: number }|null} */ (null));
	const minimum = $derived(draft?.from === committed ? draft.value : committed);

	const columns = $derived.by(() => {
		const counts = Array.from({ length: total }, () => 0);
		for (const days of attendance) counts[Math.min(days, total) - 1] += 1;
		return counts;
	});
	const tallest = $derived(Math.max(1, ...columns));
	const left = $derived(attendance.filter((days) => days < minimum).length);
	const label = $derived(minimum === 1 ? t('presence.any') : t('common.days', { count: minimum }));

	/** @param {Event & { currentTarget: HTMLInputElement }} event */
	function drag(event) {
		draft = { from: committed, value: Number(event.currentTarget.value) };
	}

	/** @param {Event & { currentTarget: HTMLInputElement }} event */
	function commit(event) {
		onpick(shareFor(Number(event.currentTarget.value), total));
	}
</script>

<div
	class="pf"
	class:dense={total > 24}
	style:--n={total}
	style:--pos={(minimum - 1) / (total - 1)}
>
	<div class="bars" aria-hidden="true">
		{#each columns as count, index (index)}
			<span class="col">
				<span class="bar" class:out={index + 1 < minimum} style:height={`${(count / tallest) * 100}%`}></span>
			</span>
		{/each}
	</div>
	<!-- svelte-ignore a11y_autofocus -->
	<input
		class="slider"
		autofocus
		type="range"
		min="1"
		max={total}
		step="1"
		value={minimum}
		aria-labelledby={labelledby}
		aria-valuetext={label}
		oninput={drag}
		onchange={commit}
	/>
	<div class="axis" aria-hidden="true">
		<span>1</span>
		<span>{total}</span>
	</div>
	<p class="summary">
		<span class="value">{label}</span>
		{#if minimum > 1}
			<span class="share">{t('presence.share', { percent: formatRate(minimum / total) })}</span>
		{/if}
	</p>
	<p class="left">
		{left === 0 ? t('presence.noneLeft') : t('presence.left', { count: left, total: attendance.length })}
	</p>
</div>

<style>
	.pf {
		--thumb: 20px;
		--gap: 3px;
		padding: 8px 12px 6px;
	}
	.pf.dense {
		--gap: 1px;
	}
	.bars {
		display: grid;
		grid-template-columns: repeat(var(--n), 1fr);
		column-gap: var(--gap);
		height: 56px;
		margin-inline: calc(var(--thumb) / 2 - ((100% - var(--thumb)) / (var(--n) - 1) - var(--gap)) / 2);
	}
	.col {
		display: flex;
		align-items: flex-end;
	}
	.bar {
		width: 100%;
		min-height: 2px;
		border-radius: 2px 2px 0 0;
		background: var(--color-primary);
		transition:
			background-color 120ms,
			opacity 120ms;
	}
	.bar.out {
		background: var(--color-base-content);
		opacity: 0.15;
	}
	.slider {
		display: block;
		width: 100%;
		height: var(--thumb);
		margin: 6px 0 0;
		background: transparent;
		appearance: none;
		cursor: pointer;
	}
	.slider::-webkit-slider-runnable-track {
		height: 4px;
		border-radius: 2px;
		background: linear-gradient(
			to right,
			color-mix(in oklch, var(--color-base-content) 15%, transparent)
				calc(var(--thumb) / 2 + var(--pos) * (100% - var(--thumb))),
			var(--color-primary) 0
		);
	}
	.slider::-moz-range-track {
		height: 4px;
		border-radius: 2px;
		background: linear-gradient(
			to right,
			color-mix(in oklch, var(--color-base-content) 15%, transparent)
				calc(var(--thumb) / 2 + var(--pos) * (100% - var(--thumb))),
			var(--color-primary) 0
		);
	}
	.slider::-webkit-slider-thumb {
		width: var(--thumb);
		height: var(--thumb);
		margin-top: calc(2px - var(--thumb) / 2);
		border: 2px solid var(--color-base-100);
		border-radius: 50%;
		background: var(--color-primary);
		box-shadow: 0 0 0 1px var(--color-primary);
		appearance: none;
	}
	.slider::-moz-range-thumb {
		width: var(--thumb);
		height: var(--thumb);
		box-sizing: border-box;
		border: 2px solid var(--color-base-100);
		border-radius: 50%;
		background: var(--color-primary);
		box-shadow: 0 0 0 1px var(--color-primary);
	}
	.slider:focus-visible {
		outline: none;
	}
	.slider:focus-visible::-webkit-slider-thumb {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
	.slider:focus-visible::-moz-range-thumb {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
	.axis {
		display: flex;
		justify-content: space-between;
		padding-inline: calc(var(--thumb) / 2 - 0.3em);
		color: var(--ink-muted);
		font-size: 0.7rem;
		font-variant-numeric: tabular-nums;
	}
	.summary {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 12px;
		margin-top: 10px;
	}
	.value {
		font-size: 0.95rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
	}
	.share,
	.left {
		color: var(--ink-muted);
		font-size: 0.78rem;
		font-variant-numeric: tabular-nums;
	}
	.left {
		margin-top: 2px;
	}
</style>
