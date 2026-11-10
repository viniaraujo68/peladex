<script>
	import {
		DateRangePicker,
		allTime,
		lastMonth,
		lastMonths,
		thisMonth
	} from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';

	/**
	 * The period a group's numbers cover, as calendar days: `''` leaves that side open, so
	 * `{ from: '', to: '' }` is all time.
	 *
	 * @type {{
	 *   from: string,
	 *   to: string,
	 *   onchange: (range: { from: string, to: string }) => void,
	 *   caption?: boolean
	 * }}
	 */
	let { from, to, onchange, caption = true } = $props();

	const presets = $derived([
		allTime(t('stats.periodAll'), 'all'),
		thisMonth(t('stats.periodMonth'), 'month'),
		lastMonth(t('stats.periodLastMonth'), 'lastMonth'),
		lastMonths(6, t('stats.period6m'), '6m'),
		lastMonths(12, t('stats.periodYear'), '12m')
	]);

	/** @param {{ from: string, to: string }} range */
	function change(range) {
		if (range.from !== from || range.to !== to) onchange(range);
	}
</script>

<div class="period">
	{#if caption}<span class="plabel">{t('stats.period')}</span>{/if}
	<DateRangePicker
		mode="date"
		{presets}
		value={{ from, to }}
		label={t('stats.period')}
		customLabel={t('stats.periodCustom')}
		fromLabel={t('filters.from')}
		toLabel={t('filters.to')}
		invalidRangeLabel={t('filters.invalidRange')}
		onchange={change}
	/>
</div>

<style>
	.period {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px;
	}
	.plabel {
		font-size: 0.68rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
</style>
