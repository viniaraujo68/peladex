<script>
	import { getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { SegmentedControl } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';
	import { getTracking } from '$lib/tracking.svelte.js';
	import EvolutionChart from './EvolutionChart.svelte';
	import UnitControl from './UnitControl.svelte';

	/**
	 * @type {{
	 *   evolution: import('$lib/types.js').Evolution,
	 *   minQualifyingMatchdays: number,
	 *   unit: import('$lib/metrics.js').Unit
	 * }}
	 */
	let { evolution, minQualifyingMatchdays, unit: requestedUnit } = $props();

	const tracking = getTracking();

	let metric = $state(/** @type {'win_rate'|'goals'|'assists'} */ ('win_rate'));

	const metrics = $derived(
		[
			{ id: 'win_rate', label: t('chart.metricRate'), on: true },
			{ id: 'goals', label: t('chart.metricGoals'), on: tracking.trackScorers },
			{
				id: 'assists',
				label: t('chart.metricAssists'),
				on: tracking.trackScorers && tracking.trackAssists
			}
		].filter((option) => option.on)
	);

	const dayView = getMatchdayTypeView();
	const unit = $derived(visibleUnit(requestedUnit, dayView.single));

	const title = $derived.by(() => {
		if (metric === 'win_rate') return t('stats.evolution');
		const name = metric === 'goals' ? t('chart.metricGoals') : t('chart.metricAssists');
		const note =
			unit === 'total'
				? t('chart.cumulative')
				: t('chart.runningAverage', { unit: t(`unit.note.${unit}`) });
		return t('common.withNote', { label: name, note });
	});
</script>

<div class="flex flex-col gap-4">
	<div class="card flex flex-col gap-4 bg-base-100 p-5">
		<div class="charthead">
			<h3 class="font-semibold">{title}</h3>
			<div class="tools">
				{#if metric !== 'win_rate'}<UnitControl />{/if}
				<SegmentedControl
					options={metrics}
					value={metric}
					label={t('chart.metric')}
					onchange={(id) => (metric = /** @type {any} */ (id))}
				/>
			</div>
		</div>
		<EvolutionChart {evolution} {metric} {unit} {minQualifyingMatchdays} />
	</div>
</div>

<style>
	.charthead {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-start;
		justify-content: space-between;
		gap: 10px;
	}
	.tools {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px;
	}
</style>
