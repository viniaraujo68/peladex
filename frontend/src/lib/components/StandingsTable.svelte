<script>
	import { formatRate } from '$lib/format.svelte.js';
	import { t, teamName } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';
	import TeamCrest from './TeamCrest.svelte';

	/**
	 * @type {{
	 *   standings: import('$lib/types.js').Standing[],
	 *   championTeamId?: number|null,
	 *   compact?: boolean
	 * }}
	 */
	let { standings, championTeamId = null, compact = false } = $props();
</script>

<div class="standings">
	<div class="scroll">
		<table class="table table-sm">
			<thead>
				<tr>
					<th class="team-col">{t('standings.team')}</th>
					<th class="num">{t('standings.points')}</th>
					<th class="num">{t('standings.played')}</th>
					<th class="num">{t('standings.wins')}</th>
					<th class="num">{t('standings.draws')}</th>
					<th class="num">{t('standings.losses')}</th>
					{#if !compact}
						<th class="num wide">{t('standings.goalsFor')}</th>
						<th class="num wide">{t('standings.goalsAgainst')}</th>
					{/if}
					<th class="num">{t('standings.goalDiff')}</th>
					<th class="num rate" title={t('standings.winRateHint')}>{t('standings.winRate')}</th>
				</tr>
			</thead>
			<tbody>
				{#each standings as row (row.team_id)}
					<tr class:champion={row.team_id === championTeamId}>
						<td class="team-col">
							<span class="team-name">
								{#if row.team_id === championTeamId}
									<Icon name="trophy" class="size-4 shrink-0 text-[var(--ink-primary)]" />
								{/if}
								<TeamCrest name={teamName(row.name)} color={row.color} class="size-4 shrink-0" />
								{teamName(row.name)}
							</span>
						</td>
						<td class="num font-semibold">{row.points}</td>
						<td class="num">{row.played}</td>
						<td class="num">{row.wins}</td>
						<td class="num">{row.draws}</td>
						<td class="num">{row.losses}</td>
						{#if !compact}
							<td class="num wide">{row.goals_for}</td>
							<td class="num wide">{row.goals_against}</td>
						{/if}
						<td class="num">{row.goal_diff > 0 ? `+${row.goal_diff}` : row.goal_diff}</td>
						<td class="num rate">{formatRate(row.win_rate)}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
</div>

<style>
	.scroll {
		overflow-x: auto;
		-webkit-overflow-scrolling: touch;
		background:
			linear-gradient(to left, var(--color-base-100) 30%, transparent) right / 1.5rem 100%
				no-repeat local,
			linear-gradient(
					to left,
					color-mix(in oklch, var(--color-base-content) 18%, transparent),
					transparent
				)
				right / 0.75rem 100% no-repeat scroll;
	}
	.table {
		overflow: clip;
		background: transparent;
	}
	.table :global(th),
	.table :global(td) {
		white-space: nowrap;
	}
	.num {
		text-align: right;
		font-variant-numeric: tabular-nums;
	}
	.rate {
		color: var(--ink-primary);
		font-weight: 600;
	}
	.team-col {
		text-align: left;
		min-width: 7rem;
		position: sticky;
		left: 0;
		z-index: 1;
	}
	td.team-col {
		background: var(--color-base-100);
	}
	tr.champion td.team-col {
		background: color-mix(in oklch, var(--color-primary) 9%, var(--color-base-100));
	}
	@media (max-width: 640px) {
		.wide {
			display: none;
		}
		.table :global(th),
		.table :global(td) {
			padding-inline: 0.375rem;
		}
		.team-col {
			min-width: 0;
		}
	}
	.team-name {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-weight: 600;
	}
	tr.champion {
		background: color-mix(in oklch, var(--color-primary) 9%, transparent);
	}
</style>
