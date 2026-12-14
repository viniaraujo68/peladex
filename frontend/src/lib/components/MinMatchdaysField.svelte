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

	/** @type {{ value: number, onchange: (value: number) => void }} */
	let { value, onchange } = $props();
</script>

<label class="mindays">
	<span>{t('player.minMatchdays')}</span>
	<input
		class="input input-sm"
		type="number"
		inputmode="numeric"
		min="1"
		max={MIN_MATCHDAYS_LIMIT}
		{value}
		onchange={(e) => {
			const next = clampMinMatchdays(e.currentTarget.value, value);
			e.currentTarget.value = String(next);
			if (next !== value) onchange(next);
		}}
	/>
</label>

<style>
	.mindays {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		font-size: 0.76rem;
		white-space: nowrap;
		color: var(--ink-muted);
	}
	.mindays input {
		width: 4.2rem;
	}
</style>
