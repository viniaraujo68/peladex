<script>
	import { DateRangePicker } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';
	import { periodPresets } from '$lib/period.js';

	/**
	 * The period a group's numbers cover, as calendar days: `''` leaves that side open, so
	 * `{ from: '', to: '' }` is all time.
	 *
	 * @type {{
	 *   from: string,
	 *   to: string,
	 *   onchange: (range: { from: string, to: string }) => void
	 * }}
	 */
	let { from, to, onchange } = $props();

	const presets = $derived(periodPresets());

	/** @param {{ from: string, to: string }} range */
	function change(range) {
		if (range.from !== from || range.to !== to) onchange(range);
	}
</script>

<DateRangePicker
	mode="date"
	{presets}
	value={{ from, to }}
	label={t('stats.period')}
	fieldLabels="beside"
	customLabel={t('stats.periodCustom')}
	fromLabel={t('filters.from')}
	toLabel={t('filters.to')}
	invalidRangeLabel={t('filters.invalidRange')}
	onchange={change}
/>
