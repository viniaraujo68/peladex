<script>
	import { onMount, untrack } from 'svelte';
	import { Combobox } from '@viniaraujo68/plinth/components';
	import { getThemeContext } from '@viniaraujo68/plinth/theme';
	import { readChartTheme } from '$lib/chartTheme.js';
	import { formatAverage, formatRate, formatShortDate } from '$lib/format.svelte.js';
	import { i18n, t } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';

	/**
	 * @type {{
	 *   evolution: import('$lib/types.js').Evolution,
	 *   metric?: 'win_rate'|'goals'|'assists',
	 *   unit?: import('$lib/metrics.js').Unit,
	 *   minQualifyingMatchdays?: number
	 * }}
	 */
	let { evolution, metric = 'win_rate', unit = 'total', minQualifyingMatchdays = 0 } = $props();

	const isRate = $derived(metric === 'win_rate');
	const isAverage = $derived(!isRate && unit !== 'total');

	/** @param {number|null|undefined} value */
	function formatValue(value) {
		if (value === null || value === undefined) return '—';
		if (isRate) return formatRate(value / 100);
		return isAverage ? formatAverage(value) : String(value);
	}

	const theme = getThemeContext();

	/**
	 * @typedef {object} Series
	 * @property {string} id
	 * @property {string} label
	 * @property {string} color
	 * @property {number[]} dash
	 * @property {string} fill
	 * @property {(number|null)[]} values
	 * @property {number} matchdays
	 * @property {boolean} defaultShown
	 */

	const HUE_COUNT = 8;
	const DASH_PATTERNS = [[], [7, 5], [10, 4, 2, 4]];
	const SWATCH_DASH_SCALE = 0.62;
	const DIRECT_LABEL_MAX_SERIES = 4;
	const DIRECT_LABEL_MIN_CANVAS = 520;
	const DIRECT_LABEL_MAX_WIDTH = 120;
	const DIRECT_LABEL_GAP = 15;
	const MAX_DEFAULT_SERIES = 5;

	let canvas = $state(/** @type {HTMLCanvasElement|undefined} */ (undefined));
	/** @type {import('chart.js').Chart | null} */
	let chart = null;
	let renderTicket = 0;

	let hiddenOverride = $state(/** @type {string[]|null} */ (null));

	const series = $derived(buildSeries(evolution, metric, unit, minQualifyingMatchdays));
	const defaultHidden = $derived(series.filter((s) => !s.defaultShown).map((s) => s.id));
	const hiddenIds = $derived(hiddenOverride ?? defaultHidden);
	const hiddenCount = $derived(series.filter((s) => hiddenIds.includes(s.id)).length);
	const allHidden = $derived(series.length > 0 && hiddenCount === series.length);
	const shownSeries = $derived(series.filter((s) => !hiddenIds.includes(s.id)));
	const addOptions = $derived(
		series.filter((s) => hiddenIds.includes(s.id)).map((s) => ({ value: s.id, label: s.label }))
	);

	/**
	 * @param {import('$lib/types.js').EvolutionSeries} s
	 * @param {number} length
	 * @param {'win_rate'|'goals'|'assists'} kind
	 * @param {import('$lib/metrics.js').Unit} per
	 * @returns {(number|null)[]}
	 */
	function valuesOf(s, length, kind, per) {
		return Array.from({ length }, (_, i) => {
			const point = s.points[i];
			if (!point) return null;
			if (kind === 'win_rate') {
				return point.win_rate === null || point.win_rate === undefined
					? null
					: point.win_rate * 100;
			}
			const count = kind === 'goals' ? point.goals : point.assists;
			if (count === null || count === undefined) return null;
			if (per === 'total') return count;
			const matches = kind === 'goals' ? point.scorer_matches : point.assist_matches;
			const days = kind === 'goals' ? point.scorer_matchdays : point.assist_matchdays;
			const divisor = per === 'match' ? matches : days;
			return divisor ? count / divisor : null;
		});
	}

	/** @param {number[]} dash */
	function swatchFill(dash) {
		if (dash.length === 0) return 'var(--swatch)';
		let offset = 0;
		const stops = dash.map((run, i) => {
			const start = offset;
			offset += run * SWATCH_DASH_SCALE;
			const paint = i % 2 === 0 ? 'var(--swatch)' : 'transparent';
			return `${paint} ${start.toFixed(2)}px ${offset.toFixed(2)}px`;
		});
		return `repeating-linear-gradient(90deg, ${stops.join(', ')})`;
	}

	/**
	 * The palette follows the ranking, with the series shown by default first, so those never share
	 * a color and dashes only start past the eighth series.
	 *
	 * @param {import('$lib/types.js').Evolution|undefined} data
	 * @param {'win_rate'|'goals'|'assists'} kind
	 * @param {import('$lib/metrics.js').Unit} per
	 * @param {number} minQualifying
	 * @returns {Series[]}
	 */
	function buildSeries(data, kind, per, minQualifying) {
		const length = data?.dates?.length ?? 0;
		const base = (data?.series ?? []).map((s) => ({
			id: String(s.player_id),
			label: s.name,
			values: valuesOf(s, length, kind, per),
			matchdays: s.points.at(-1)?.matchdays ?? 0
		}));
		const ranked = [...base].sort((a, b) => (currentValue(b) ?? 0) - (currentValue(a) ?? 0));
		const rated = kind === 'win_rate' || per !== 'total';
		const eligible = ranked.filter((s) => !rated || s.matchdays >= minQualifying);
		const shown = new Set(
			(base.length <= MAX_DEFAULT_SERIES ? base : eligible.slice(0, MAX_DEFAULT_SERIES)).map(
				(s) => s.id
			)
		);
		const slots = new Map(
			[...ranked.filter((s) => shown.has(s.id)), ...ranked.filter((s) => !shown.has(s.id))].map(
				(s, i) => [s.id, i]
			)
		);
		return base.map((s) => {
			const slot = slots.get(s.id) ?? 0;
			const dash = DASH_PATTERNS[Math.min(Math.floor(slot / HUE_COUNT), DASH_PATTERNS.length - 1)];
			return {
				...s,
				color: `var(--series-${(slot % HUE_COUNT) + 1})`,
				dash,
				fill: swatchFill(dash),
				defaultShown: shown.has(s.id)
			};
		});
	}

	/** @param {{ values: (number|null)[] }} s */
	function currentValue(s) {
		for (let i = s.values.length - 1; i >= 0; i--) {
			if (s.values[i] !== null) return s.values[i];
		}
		return null;
	}

	/** @param {string} id */
	function isHidden(id) {
		return hiddenIds.includes(id);
	}

	/** @param {string} id */
	function toggle(id) {
		hiddenOverride = isHidden(id)
			? hiddenIds.filter((h) => h !== id)
			: [...hiddenIds, id];
		syncVisibility();
	}

	function showAll() {
		hiddenOverride = [];
		syncVisibility();
	}

	function hideAll() {
		hiddenOverride = series.map((s) => s.id);
		syncVisibility();
	}

	function syncVisibility() {
		if (!chart) return;
		series.forEach((s, i) => chart?.setDatasetVisibility(i, !isHidden(s.id)));
		chart.update();
	}

	/**
	 * @param {string[]} dates
	 * @param {Series[]} entries
	 */
	async function render(dates, entries) {
		const ticket = ++renderTicket;
		const { Chart } = await import('chart.js/auto');
		if (ticket !== renderTicket) return;
		if (chart) chart.destroy();
		if (!canvas) return;

		const host = canvas.parentElement ?? document.body;
		const theme = readChartTheme(host);
		const textColor = theme.text;
		const axisColor = theme.axis;
		const gridColor = theme.grid;
		const crosshairColor = theme.ink(28, 'rgba(127,127,127,0.3)');
		const surface = theme.surface;
		const fontFamily = getComputedStyle(host).fontFamily;
		const labelFont = `500 11px ${fontFamily}`;

		const hiddenNow = untrack(() => new Set(hiddenIds));
		const labels = dates.map(formatShortDate);
		const pointRadius = dates.length <= 24 ? 4 : 0;

		const datasets = entries.map((s) => {
			const color = theme.read(s.color, '#2a78d6');
			return {
				label: s.label,
				data: [...s.values],
				borderColor: color,
				backgroundColor: color,
				hidden: hiddenNow.has(s.id),
				tension: 0.3,
				borderWidth: 2,
				borderDash: s.dash,
				pointRadius,
				pointBorderColor: surface,
				pointBorderWidth: pointRadius > 0 ? 2 : 0,
				pointHoverRadius: 5,
				pointHoverBorderColor: surface,
				pointHoverBorderWidth: 2
			};
		});

		const padding = { top: 8, right: 8, bottom: 0, left: 0 };

		/** @param {import('chart.js').Chart} c */
		function visibleIndexes(c) {
			return c.data.datasets.map((_, i) => i).filter((i) => c.isDatasetVisible(i));
		}

		/** @param {import('chart.js').Chart} c */
		function directLabelsFit(c) {
			const shown = visibleIndexes(c);
			return (
				shown.length >= 1 &&
				shown.length <= DIRECT_LABEL_MAX_SERIES &&
				c.width >= DIRECT_LABEL_MIN_CANVAS
			);
		}

		const crosshair = {
			id: 'crosshair',
			/** @param {import('chart.js').Chart} c */
			beforeDatasetsDraw(c) {
				const active = c.getActiveElements();
				if (active.length === 0) return;
				const { x } = active[0].element;
				const ctx = c.ctx;
				ctx.save();
				ctx.beginPath();
				ctx.lineWidth = 1;
				ctx.strokeStyle = crosshairColor;
				ctx.moveTo(x, c.chartArea.top);
				ctx.lineTo(x, c.chartArea.bottom);
				ctx.stroke();
				ctx.restore();
			}
		};

		const directLabels = {
			id: 'directLabels',
			/** @param {import('chart.js').Chart} c */
			beforeLayout(c) {
				if (!directLabelsFit(c)) {
					padding.right = 8;
					return;
				}
				c.ctx.save();
				c.ctx.font = labelFont;
				const widest = visibleIndexes(c).reduce(
					(max, i) => Math.max(max, c.ctx.measureText(String(c.data.datasets[i].label)).width),
					0
				);
				c.ctx.restore();
				padding.right = 10 + Math.min(Math.ceil(widest), DIRECT_LABEL_MAX_WIDTH);
			},
			/** @param {import('chart.js').Chart} c */
			afterDatasetsDraw(c) {
				if (!directLabelsFit(c)) return;
				/** @type {{ x: number, y: number, text: string }[]} */
				const placed = [];
				for (const i of visibleIndexes(c)) {
					const values = c.data.datasets[i].data;
					let last = -1;
					for (let k = values.length - 1; k >= 0; k--) {
						if (values[k] !== null && values[k] !== undefined) {
							last = k;
							break;
						}
					}
					if (last < 0) continue;
					const element = c.getDatasetMeta(i).data[last];
					if (!element) continue;
					placed.push({ x: element.x, y: element.y, text: String(c.data.datasets[i].label) });
				}
				placed.sort((a, b) => a.y - b.y);
				let floor = c.chartArea.top + 6;
				for (const p of placed) {
					p.y = Math.min(Math.max(p.y, floor), c.chartArea.bottom);
					floor = p.y + DIRECT_LABEL_GAP;
				}
				const ctx = c.ctx;
				ctx.save();
				ctx.font = labelFont;
				ctx.fillStyle = textColor;
				ctx.textAlign = 'left';
				ctx.textBaseline = 'middle';
				for (const p of placed) ctx.fillText(p.text, p.x + 8, p.y, DIRECT_LABEL_MAX_WIDTH);
				ctx.restore();
			}
		};

		chart = new Chart(canvas, {
			type: 'line',
			data: { labels, datasets },
			plugins: [crosshair, directLabels],
			options: {
				responsive: true,
				maintainAspectRatio: false,
				layout: { padding },
				interaction: { mode: 'index', intersect: false },
				plugins: {
					legend: { display: false },
					tooltip: {
						...theme.tooltip,
						boxPadding: 4,
						usePointStyle: true,
						filter: (item) => item.parsed.y !== null,
						itemSort: (a, b) => (b.parsed.y ?? 0) - (a.parsed.y ?? 0),
						callbacks: {
							labelPointStyle: () => ({ pointStyle: 'line', rotation: 0 }),
							labelColor: (ctx) => {
								const color = String(ctx.dataset.borderColor);
								return { borderColor: color, backgroundColor: color, borderWidth: 2 };
							},
							label: (ctx) => `${ctx.dataset.label}: ${formatValue(ctx.parsed.y)}`
						}
					}
				},
				scales: {
					x: { grid: { color: gridColor }, ticks: { color: axisColor } },
					y: isRate
						? {
								min: 0,
								max: 100,
								grid: { color: gridColor },
								ticks: { color: axisColor, callback: (v) => formatRate(Number(v) / 100) }
							}
						: {
								beginAtZero: true,
								grid: { color: gridColor },
								ticks: isAverage ? { color: axisColor } : { color: axisColor, precision: 0 }
							}
				}
			}
		});

		theme.dispose();
	}

	onMount(() => () => chart?.destroy());

	$effect(() => {
		const dates = evolution?.dates;
		const entries = series;
		metric;
		unit;
		i18n.locale;
		theme.preference;
		theme.dark;
		if (!canvas || !dates || !entries) return;
		render(dates, entries);
	});
</script>

{#if evolution.dates.length === 0}
	<div class="px-5 py-12 text-center text-base-content/65">{t('chart.empty')}</div>
{:else}
	<div class="evolution">
		<div class="chart-wrap">
			<canvas bind:this={canvas}></canvas>
			{#if allHidden}
				<p class="empty-overlay">{t('chart.allHidden')}</p>
			{/if}
		</div>

		{#if series.length >= 2}
			<div class="legend" role="group" aria-label={t('chart.series')}>
				{#each shownSeries as s (s.id)}
					<button
						type="button"
						class="chip"
						aria-label={t('chart.removeSeries', { name: s.label })}
						onclick={() => toggle(s.id)}
					>
						<span class="swatch" style="--swatch: {s.color}; --fill: {s.fill}"></span>
						<span class="name">{s.label}</span>
						<span class="value">{formatValue(currentValue(s))}</span>
						<Icon name="close" class="size-3 opacity-55" />
					</button>
				{/each}
				{#if addOptions.length}
					<Combobox
						options={addOptions}
						bind:value={() => null, (id) => id && toggle(id)}
						placeholder={t('players.search')}
						emptyLabel={t('day.playerNoMatch')}
						aria-label={t('chart.addSeries')}
						class="add"
					>
						{#snippet option(item)}
							{@const s = series.find((entry) => entry.id === item.value)}
							<span class="opt">
								<span class="name">{item.label}</span>
								{#if s}<span class="value">{formatValue(currentValue(s))}</span>{/if}
							</span>
						{/snippet}
					</Combobox>
				{/if}
				<div class="legend-actions">
					{#if hiddenCount > 0}
						<button type="button" class="reset" onclick={showAll}>
							{t('chart.showAll')}
						</button>
					{/if}
					{#if hiddenCount < series.length}
						<button type="button" class="reset" onclick={hideAll}>
							{t('chart.showNone')}
						</button>
					{/if}
				</div>
			</div>
		{/if}
	</div>
{/if}

<style>
	.evolution {
		display: flex;
		flex-direction: column;
		gap: 14px;
	}
	.chart-wrap {
		position: relative;
		height: 320px;
		width: 100%;
	}
	.empty-overlay {
		position: absolute;
		inset: 0;
		display: flex;
		align-items: center;
		justify-content: center;
		margin: 0;
		font-size: 0.85rem;
		color: color-mix(in oklch, var(--color-base-content) 60%, transparent);
		pointer-events: none;
	}
	.legend {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		min-height: 36px;
		padding: 6px 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 14%, transparent);
		border-radius: var(--radius-field, 0.5rem);
		background-color: var(--color-base-100);
		font-size: 0.8rem;
		line-height: 1.2;
		cursor: pointer;
		transition:
			background-color 0.15s,
			border-color 0.15s,
			opacity 0.15s;
	}
	.chip:hover {
		background-color: color-mix(in oklch, var(--color-base-content) 6%, var(--color-base-100));
	}
	.chip:focus-visible,
	.reset:focus-visible {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
	.swatch {
		flex: none;
		width: 18px;
		height: 7px;
		border-radius: 2px;
		background: var(--fill);
	}
	.name {
		font-weight: 500;
		color: var(--color-base-content);
	}
	.value {
		color: color-mix(in oklch, var(--color-base-content) 62%, transparent);
		font-variant-numeric: tabular-nums;
	}
	.opt {
		display: flex;
		justify-content: space-between;
		gap: 12px;
	}
	.legend :global(.add) {
		width: 13rem;
		max-width: 100%;
	}
	.reset {
		min-height: 36px;
		padding: 6px 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field, 0.5rem);
		background-color: transparent;
		color: var(--ink-muted);
		font-size: 0.8rem;
		font-weight: 600;
		cursor: pointer;
	}
	.reset:hover {
		background-color: color-mix(in oklch, var(--color-base-content) 7%, transparent);
		color: var(--color-base-content);
	}
	.legend-actions {
		display: flex;
		gap: 6px;
	}
	@media (max-width: 560px) {
		.chip,
		.reset {
			min-height: 44px;
		}
	}
</style>
