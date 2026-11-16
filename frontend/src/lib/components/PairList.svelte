<script>
	import { formatRate, formatRateDelta, rateClass } from '$lib/format.svelte.js';
	import { t } from '$lib/i18n.svelte.js';
	import { rowLinks } from '$lib/rowLinks.js';
	import MinDaysField from './MinDaysField.svelte';

	/**
	 * @type {{
	 *   rows: import('$lib/types.js').PairRow[],
	 *   title: string,
	 *   rateLabel: string,
	 *   rateWithoutLabel: string,
	 *   peerLabel: string,
	 *   minDays: number,
	 *   onMinDays: (value: number) => void,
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
		minDays,
		onMinDays,
		playerHref,
		limit = 6
	} = $props();

	let expanded = $state(false);

	/** @param {import('$lib/types.js').PairRow} row */
	const deltaClass = (row) => (row.delta === null ? 'muted' : rateClass(row.delta));

	const comparable = $derived(rows.filter((r) => r.delta !== null));
	const shown = $derived.by(() => {
		if (expanded) return rows;
		const best = comparable.slice(0, limit);
		const worst = comparable.slice(-limit).filter((r) => !best.includes(r));
		const rest = rows.filter((r) => r.delta === null).slice(0, 3);
		return [...best, ...worst.reverse(), ...rest];
	});
</script>

{#snippet delta(/** @type {import('$lib/types.js').PairRow} */ row)}
	{#if row.delta === null}
		<span title={t('player.neverApart')}>—</span>
	{:else}
		{formatRateDelta(row.delta)}
	{/if}
{/snippet}

<section class="card flex flex-col gap-3 bg-base-100 p-5">
	<div class="head">
		<h3 class="font-semibold">{title}</h3>
		<MinDaysField value={minDays} onchange={onMinDays} />
	</div>

	{#if rows.length === 0}
		<p class="empty">{t('player.needMoreDays', { count: minDays })}</p>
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
					{#each shown as row (row.player_id)}
						<tr class:linked={playerHref}>
							<td class="pin">
								{#if playerHref}
									<a class="link-hover font-medium" href={playerHref(row.player_id)}>{row.name}</a>
								{:else}
									<span class="font-medium">{row.name}</span>
								{/if}
							</td>
							<td class="num early {deltaClass(row)}">{@render delta(row)}</td>
							<td class="num muted">{row.days}</td>
							<td class="num">{formatRate(row.win_rate)}</td>
							<td class="num muted">
								{#if row.win_rate_without === null}
									<span title={t('player.neverApart')}>—</span>
								{:else}
									{formatRate(row.win_rate_without)}
									<span class="sub">({row.days_without})</span>
								{/if}
							</td>
							<td class="num late {deltaClass(row)}">{@render delta(row)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		{#if rows.length > shown.length || expanded}
			<button
				type="button"
				class="btn btn-ghost btn-xs self-start"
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
	.hint {
		margin-top: 3px;
		font-size: 0.76rem;
		color: var(--ink-muted);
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
