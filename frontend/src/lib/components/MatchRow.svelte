<script>
	import { t, teamName } from '$lib/i18n.svelte.js';
	import GoalMark from './GoalMark.svelte';
	import Icon from './Icon.svelte';
	import TeamCrest from './TeamCrest.svelte';

	/**
	 * @typedef {{ key: string|number, player: string, assist?: string|null, ownGoal?: boolean }} RowGoal
	 * @typedef {{ key: string|number, player: string, kind: 'in'|'out' }} RowChange
	 */

	/**
	 * @type {{
	 *   homeName: string,
	 *   awayName: string,
	 *   homeScore: number,
	 *   awayScore: number,
	 *   homeColor?: string,
	 *   awayColor?: string,
	 *   homeGoals?: RowGoal[],
	 *   awayGoals?: RowGoal[],
	 *   homeChanges?: RowChange[],
	 *   awayChanges?: RowChange[],
	 *   homeKeeper?: string|null,
	 *   awayKeeper?: string|null,
	 *   showGoals?: boolean,
	 *   showAssist?: boolean
	 * }}
	 */
	let {
		homeName,
		awayName,
		homeScore,
		awayScore,
		homeColor = '',
		awayColor = '',
		homeGoals = [],
		awayGoals = [],
		homeChanges = [],
		awayChanges = [],
		homeKeeper = null,
		awayKeeper = null,
		showGoals = true,
		showAssist = false
	} = $props();
</script>

<div class="match">
	<span class="side home" class:win={homeScore > awayScore}>
		<TeamCrest name={teamName(homeName)} color={homeColor} />
		<span class="tname">{teamName(homeName)}</span>
	</span>
	<span class="score">{homeScore}<i>x</i>{awayScore}</span>
	<span class="side away" class:win={awayScore > homeScore}>
		<span class="tname">{teamName(awayName)}</span>
		<TeamCrest name={teamName(awayName)} color={awayColor} />
	</span>
	{#snippet changeChip(/** @type {RowChange} */ change)}
		<span
			class="badge badge-soft badge-xs change"
			class:out={change.kind === 'out'}
			title={t(change.kind === 'in' ? 'day.completedTeam' : 'day.satOut', { name: change.player })}
		>
			{change.kind === 'in' ? '+' : '−'}{change.player}
		</span>
	{/snippet}
	{#snippet keeperChip(/** @type {string} */ keeper)}
		<span class="badge badge-soft badge-xs change keeper" title={t('day.keptGoal', { name: keeper })}>
			<Icon name="glove" class="size-3" />{keeper}
		</span>
	{/snippet}
	{#if homeChanges.length + awayChanges.length > 0 || homeKeeper || awayKeeper}
		<span class="ccol home">
			{#each homeChanges as change (change.key)}
				{@render changeChip(change)}
			{/each}
			{#if homeKeeper}{@render keeperChip(homeKeeper)}{/if}
		</span>
		<span></span>
		<span class="ccol away">
			{#if awayKeeper}{@render keeperChip(awayKeeper)}{/if}
			{#each awayChanges as change (change.key)}
				{@render changeChip(change)}
			{/each}
		</span>
	{/if}
	{#if showGoals && homeGoals.length + awayGoals.length > 0}
		<span class="gcol home">
			{#each homeGoals as goal (goal.key)}
				<GoalMark
					mirror
					player={goal.player}
					assist={goal.assist}
					ownGoal={goal.ownGoal}
					{showAssist}
				/>
			{/each}
		</span>
		<span class="gsep"></span>
		<span class="gcol away">
			{#each awayGoals as goal (goal.key)}
				<GoalMark
					player={goal.player}
					assist={goal.assist}
					ownGoal={goal.ownGoal}
					{showAssist}
				/>
			{/each}
		</span>
	{/if}
</div>

<style>
	.match {
		display: grid;
		grid-template-columns: 1fr auto 1fr;
		align-items: center;
		gap: 8px;
		padding: 7px 10px;
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-base-content) 4%, transparent);
		font-size: 0.86rem;
	}
	.side {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
		overflow-wrap: anywhere;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.02em;
	}
	.side.home {
		justify-content: flex-end;
		text-align: right;
	}
	.side.away {
		justify-content: flex-start;
		text-align: left;
	}
	.tname {
		min-width: 0;
	}
	.side.win {
		color: var(--color-base-content);
		font-weight: 700;
	}
	.score {
		font-variant-numeric: tabular-nums;
		font-weight: 700;
		white-space: nowrap;
	}
	.score i {
		margin: 0 3px;
		font-style: normal;
		opacity: 0.4;
		font-weight: 400;
	}
	.ccol {
		display: flex;
		flex-wrap: wrap;
		gap: 3px;
		min-width: 0;
		margin-top: -4px;
	}
	.ccol.home {
		justify-content: flex-end;
	}
	.change {
		font-weight: 600;
	}
	.change.out {
		color: var(--ink-muted);
	}
	.change.keeper {
		gap: 3px;
		color: var(--ink-muted);
	}
	.gcol {
		display: flex;
		flex-direction: column;
		gap: 2px;
		margin-top: 4px;
		min-width: 0;
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.gcol.home {
		align-items: flex-end;
		text-align: right;
	}
	.gcol.away {
		align-items: flex-start;
		text-align: left;
	}
</style>
