<script>
	import { Avatar } from '@viniaraujo68/plinth/components';
	import { formatRate } from '$lib/format.svelte.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';

	/**
	 * @type {{
	 *   ranking: import('$lib/types.js').PlayerRow[],
	 *   photoOf: (playerId: number) => string|null,
	 *   playerHref: (playerId: number) => string
	 * }}
	 */
	let { ranking, photoOf, playerHref } = $props();

	const rows = $derived(
		[...ranking].sort((a, b) => a.name.localeCompare(b.name, localeTag()))
	);
</script>

<ul class="roster">
	{#each rows as row (row.player_id)}
		<li>
			<a class="person" href={playerHref(row.player_id)}>
				<Avatar name={row.name} src={photoOf(row.player_id)} size="2.75rem" />
				<span class="who">
					<span class="name">{row.name}</span>
					<span class="note">{t('common.days', { count: row.matchdays })}</span>
					{#if row.lines?.length}
						<span class="lines">
							{#each row.lines as line (line)}
								<span class="badge badge-soft badge-xs">{t(`line.short.${line}`)}</span>
							{/each}
						</span>
					{/if}
				</span>
				<span class="rate">
					<span class="value">{formatRate(row.win_rate)}</span>
					<span class="note">{t('ranking.winRate')}</span>
				</span>
			</a>
		</li>
	{/each}
</ul>

<style>
	.roster {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(min(270px, 100%), 1fr));
		gap: 10px;
	}
	.person {
		display: flex;
		align-items: center;
		gap: 12px;
		padding: 10px 14px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-box);
		background: var(--color-base-100);
	}
	.person:hover {
		border-color: color-mix(in oklch, var(--color-primary) 55%, transparent);
	}
	.who,
	.rate {
		display: flex;
		flex-direction: column;
		min-width: 0;
	}
	.who {
		flex: 1;
	}
	.rate {
		align-items: flex-end;
	}
	.lines {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-top: 3px;
	}
	.name {
		font-weight: 600;
		overflow-wrap: anywhere;
	}
	.value {
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		color: var(--ink-primary);
	}
	.note {
		font-size: 0.72rem;
		color: var(--ink-muted);
	}
</style>
