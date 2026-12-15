<script>
	/**
	 * @type {{
	 *   value: number,
	 *   max: number,
	 *   labelledby: string,
	 *   valuetext: (value: number) => string,
	 *   oncommit: (value: number) => void,
	 *   above?: import('svelte').Snippet<[number]>,
	 *   below?: import('svelte').Snippet<[number]>
	 * }}
	 */
	let { value, max, labelledby, valuetext, oncommit, above, below } = $props();

	let draft = $state(/** @type {{ from: number, value: number }|null} */ (null));
	const live = $derived(draft?.from === value ? draft.value : value);
</script>

<div class="step" style:--pos={(live - 1) / (max - 1)}>
	{@render above?.(live)}
	<!-- svelte-ignore a11y_autofocus -->
	<input
		class="slider"
		type="range"
		autofocus
		min="1"
		{max}
		step="1"
		value={live}
		aria-labelledby={labelledby}
		aria-valuetext={valuetext(live)}
		oninput={(event) => (draft = { from: value, value: Number(event.currentTarget.value) })}
		onchange={(event) => oncommit(Number(event.currentTarget.value))}
	/>
	<div class="axis" aria-hidden="true">
		<span>1</span>
		<span>{max}</span>
	</div>
	{@render below?.(live)}
</div>

<style>
	.step {
		--thumb: 22px;
		padding: 8px 12px 6px;
	}
	.slider {
		display: block;
		width: 100%;
		height: 36px;
		margin: 0;
		background: transparent;
		appearance: none;
		cursor: pointer;
		touch-action: none;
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
		margin-top: -6px;
		padding-inline: calc(var(--thumb) / 2 - 0.3em);
		color: var(--ink-muted);
		font-size: 0.7rem;
		font-variant-numeric: tabular-nums;
	}
	.step :global(.step-summary) {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 12px;
		margin-top: 10px;
	}
	.step :global(.step-value) {
		font-size: 0.95rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
	}
	.step :global(.step-note) {
		color: var(--ink-muted);
		font-size: 0.78rem;
		font-variant-numeric: tabular-nums;
	}
</style>
