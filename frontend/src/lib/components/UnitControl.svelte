<script>
	import { SegmentedControl } from '@viniaraujo68/plinth/components';
	import { page } from '$app/state';
	import { replaceParams } from '$lib/groupView.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { SINGLE_MATCH_UNITS, getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { DEFAULT_UNIT, parseUnit, unitOptions } from '$lib/metrics.js';

	const dayView = getMatchdayTypeView();
	const unit = $derived(visibleUnit(parseUnit(page.url.searchParams.get('per')), dayView.single));
</script>

<SegmentedControl
	options={unitOptions(dayView.single ? SINGLE_MATCH_UNITS : undefined)}
	value={unit}
	label={t('unit.label')}
	size="sm"
	class="touch"
	onchange={(id) => replaceParams({ per: id === DEFAULT_UNIT ? null : id })}
/>
