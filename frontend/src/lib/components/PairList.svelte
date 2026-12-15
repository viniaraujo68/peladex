<script>
	import { formatRate, formatRateDelta, rateClass } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { rowLinks } from '$lib/rowLinks.js';
	import MinMatchdaysField from './MinMatchdaysField.svelte';

	/**
	 * @type {{
	 *   rows: import('$lib/types.js').PairRow[],
	 *   title: string,
	 *   rateLabel: string,
	 *   rateWithoutLabel: string,
	 *   peerLabel: string,
	 *   minMatchdays: number,
	 *   counts: number[],
	 *   noun: 'partners'|'opponents',
	 *   onMinMatchdays: (value: number) => void,
	 *   playerHref?: (playerId: number) => string,
	 *   limit?: number
	 * }}
	 */
	let {
		rows,
		title,
		rateLabel,
		rateWithoutLabel,
		peerLabel,
		minMatchdays,
		counts,
		noun,
		onMinMatchdays,
		playerHref,
		limit = 6
	} = $props();

	let expanded = $state(false);

	/** @param {import('$lib/types.js').PairRow} row */
	const deltaClass = (row) => (row.delta === null ? 'muted' : rateClass(row.delta));

	const comparable = $derived(rows.filter((r) => r.delta !== null));
	const best = $derived(expanded ? rows : comparable.slice(0, limit));
	const worst = $derived(
		expanded ? [] : comparable.slice(Math.max(limit, comparable.length - limit))
	);
	const rest = $derived(expanded ? [] : rows.filter((r) => r.delta === null).slice(0, 3));
	const hiddenMiddle = $derived(comparable.length - best.length - worst.length);
	const shownCount = $derived(best.length + worst.length + rest.length);
</script>

{#snippet delta(/** @type {import('$lib/types.js').PairRow} */ row)}
	{#if row.delta === null}
		<span title={t('player.neverApart')}>—</span>
	{:else}
		{formatRateDelta(row.delta)}
	{/if}
{/snippet}

{#snippet pairRow(/** @type {import('$lib/types.js').PairRow} */ row)}
	<tr class:linked={playerHref}>
		<td class="pin">
			{#if playerHref}
				<a class="link-hover font-medium" href={playerHref(row.player_id)}>{row.name}</a>
			{:else}
				<span class="font-medium">{row.name}</span>
			{/if}
		</td>
		<td class="num early {deltaClass(row)}">{@render delta(row)}</td>
		<td class="num muted">{row.matchdays}</td>
		<td class="num">{formatRate(row.win_rate)}</td>
		<td class="num muted">
			{#if row.win_rate_without === null}
				<span title={t('player.neverApart')}>—</span>
			{:else}
				{formatRate(row.win_rate_without)}
				<span class="sub">({row.matchdays_without})</span>
			{/if}
		</td>
		<td class="num late {deltaClass(row)}">{@render delta(row)}</td>
	</tr>
{/snippet}

<section class="card flex flex-col gap-3 bg-base-100 p-5">
	<div class="head">
		<h3 class="font-semibold">{title}</h3>
		<MinMatchdaysField value={minMatchdays} {counts} {noun} onchange={onMinMatchdays} />
	</div>

	{#if rows.length === 0}
		<p class="empty">{t('player.needMoreDays', { count: minMatchdays })}</p>
	{:else}
		<div class="scroll">
			<table class="table table-sm">
				<thead>
					<tr>
						<th class="pin">{peerLabel}</th>
						<th class="num early">{t('player.delta')}</th>
						<th class="num">{t('player.days')}</th>
						<th class="num">{rateLabel}</th>
						<th class="num">{rateWithoutLabel}</th>
						<th class="num late">{t('player.delta')}</th>
					</tr>
				</thead>
				<tbody {@attach rowLinks}>
					{#each best as row (row.player_id)}
						{@render pairRow(row)}
					{/each}
					{#if !expanded && hiddenMiddle > 0}
						<tr class="gap">
							<td colspan="6">
								<button
									type="button"
									class="btn btn-ghost btn-xs max-sm:btn-sm"
									aria-label={`${t('common.all')} (${rows.length})`}
									onclick={() => (expanded = true)}>⋯ +{hiddenMiddle}</button
								>
							</td>
						</tr>
					{/if}
					{#each [...worst, ...rest] as row (row.player_id)}
						{@render pairRow(row)}
					{/each}
				</tbody>
			</table>
		</div>
		{#if rows.length > shownCount || expanded}
			<button
				type="button"
				class="btn btn-ghost btn-xs max-sm:btn-sm self-start"
				onclick={() => (expanded = !expanded)}
			>
				{expanded ? t('common.close') : t('common.all')} ({rows.length})
			</button>
		{/if}
	{/if}
</section>

<style>
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.scroll {
		overflow-x: auto;
	}
	.scroll > table {
		overflow: visible;
	}
	.pin {
		position: sticky;
		left: 0;
		z-index: 1;
	}
	td.pin {
		background: var(--color-base-100);
	}
	.linked {
		cursor: pointer;
	}
	tr.gap td {
		padding-block: 0;
		text-align: center;
		border-bottom: 1px dashed color-mix(in oklch, var(--color-base-content) 18%, transparent);
	}
	tr.gap .btn {
		color: var(--ink-muted);
		font-variant-numeric: tabular-nums;
	}
	.early {
		display: none;
	}
	@media (max-width: 640px) {
		.early {
			display: table-cell;
		}
		.late {
			display: none;
		}
	}
	.num {
		text-align: right;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.muted {
		color: var(--ink-muted);
	}
	.sub {
		font-size: 0.72em;
		opacity: 0.75;
	}
	.empty {
		padding: 20px 0;
		text-align: center;
		font-size: 0.86rem;
		color: var(--ink-muted);
	}
	:global(.rate-pos) {
		color: color-mix(in oklab, var(--color-success) 82%, var(--color-base-content));
		font-weight: 600;
	}
	:global(.rate-neg) {
		color: color-mix(in oklab, var(--color-error) 90%, var(--color-base-content));
		font-weight: 600;
	}
</style>
