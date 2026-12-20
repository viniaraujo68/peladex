<script>
	import { page } from '$app/state';
	import { playerBoardRanks, playerBoards } from '$lib/boards.js';
	import { formatNumber, formatRate, formatShortDate } from '$lib/format.svelte.js';
	import { localeTag, t, teamName } from '$lib/i18n.svelte.js';
	import { getMatchdayTypeView, visibleUnit } from '$lib/matchdayType.js';
	import { parseUnit } from '$lib/metrics.js';
	import { presenceParam, withPresence } from '$lib/presence.js';
	import { coverageTracking } from '$lib/tracking.svelte.js';
	import Icon from './Icon.svelte';
	import FormDots from './FormDots.svelte';
	import PairList from './PairList.svelte';
	import PlayerCharts from './PlayerCharts.svelte';
	import PlayerBoardRanks from './PlayerBoardRanks.svelte';

	/**
	 * @type {{
	 *   detail: import('$lib/types.js').PlayerDetail,
	 *   stats: import('$lib/types.js').Stats,
	 *   boardHref: (board: string) => string,
	 *   evolution: import('$lib/types.js').Evolution,
	 *   minMatchdays: number,
	 *   onMinMatchdays: (value: number) => void,
	 *   playerHref?: (playerId: number) => string
	 * }}
	 */
	let {
		detail,
		stats,
		boardHref,
		evolution,
		minMatchdays,
		onMinMatchdays,
		playerHref
	} = $props();

	const summary = $derived(detail.summary);
	const keeper = $derived(summary.goalkeeping);
	const showGoals = $derived(summary.goals !== null);
	const showAssists = $derived(showGoals && summary.assists !== null);
	const goals = $derived(summary.goals ?? 0);
	const goalStreak = $derived(summary.goal_streak ?? 0);
	const scorerMatches = $derived(summary.scorer_matches);

	const RANKS_SHOWN = 6;

	const dayView = getMatchdayTypeView();
	const presence = $derived(presenceParam(page.url.searchParams));
	const ranked = $derived(withPresence(stats, presence));
	const ranks = $derived(
		playerBoardRanks(
			playerBoards({
				ranking: ranked.ranking,
				coverage: ranked.coverage,
				minimum: ranked.min_qualifying_matchdays,
				presence,
				unit: visibleUnit(parseUnit(page.url.searchParams.get('per')), dayView.single),
				tracking: coverageTracking(ranked.coverage)
			}),
			ranked.ranking,
			detail.player_id,
			localeTag(),
			RANKS_SHOWN
		)
	);
</script>

<div class="profile">
	{#if summary.matchdays === 0}
		<div class="card bg-base-100 px-5 py-12 text-center text-base-content/65">
			{t('player.noMatchdaysInFilter')}
		</div>
	{:else}
		<section class="sgroup form">
			<div class="fcell">
				<span class="tl">{t('ranking.form')}</span>
				<span class="fline">
					<span class="tv">{formatRate(summary.recent_win_rate)}</span>
					<FormDots form={summary.recent_form} />
				</span>
			</div>
			<div class="fcell">
				<span class="tl">{t('ranking.presence')}</span>
				<span class="tv">{formatRate(summary.presence)}</span>
			</div>
			<div class="fcell">
				<span class="tl">{t('player.runs')}</span>
				{#if showGoals}
					<span class="ts strong">
						{goalStreak > 0
							? t(summary.absent_matchdays > 0 ? 'player.scoringRunPlayed' : 'player.scoringRun', {
									count: goalStreak
								})
							: t('player.droughtRun', { count: summary.goal_drought ?? 0 })}
					</span>
				{/if}
				<span class="ts strong">
					{summary.absent_matchdays > 0
						? t('player.awayRun', { count: summary.absent_matchdays })
						: t('player.presenceRun', { count: summary.presence_streak })}
				</span>
			</div>
		</section>

		{#if ranks.length}
			<section class="sgroup" style:--cols={1}>
				<h3 class="gtitle">{t('player.boardRanks')}</h3>
				<PlayerBoardRanks {ranks} {boardHref} />
			</section>
		{/if}

		<div class="groups">
			<section class="sgroup" style:--cols={3}>
				<h3 class="gtitle">{t('player.performance')}</h3>
				<div class="pstat">
					<span class="tl">{t('ranking.matches')}</span>
					<span class="tv">{summary.matches}</span>
					<span class="ts">
						{t('player.matchesPerDay', {
							value: formatNumber(summary.matches_per_matchday),
							count: summary.matches_per_matchday
						})}
					</span>
				</div>
				<div class="pstat">
					<span class="tl">{t('player.points')}</span>
					<span class="tv">{summary.points}</span>
				</div>
				<div class="pstat">
					<span class="tl">{t('player.record')}</span>
					<span class="tv record">
						{t('player.recordValue', {
							wins: summary.wins,
							draws: summary.draws,
							losses: summary.losses
						})}
					</span>
				</div>
			</section>
			{#if showGoals}
				<section class="sgroup" style:--cols={2}>
					<h3 class="gtitle">{t('ranking.goals')}</h3>
					<div class="pstat">
						<span class="tl">{t('ranking.goals')}</span>
						<span class="tv">{goals}</span>
						<span class="ts">
							{t('player.perMatch', { value: formatNumber(summary.goals_per_match) })}
						</span>
						<span class="ts">
							{t('player.perDay', { value: formatNumber(summary.goals_per_matchday) })}
						</span>
						{#if goals >= scorerMatches && scorerMatches > 0}
							<span class="ts">
								{t('player.goalsPerMatchValue', {
									value: formatNumber(goals / scorerMatches),
									count: goals / scorerMatches
								})}
							</span>
						{:else if goals > 0}
							<span class="ts">
								{t('player.goalEvery', { value: formatNumber(scorerMatches / goals) })}
							</span>
						{/if}
					</div>
					<div class="pstat">
						<span class="tl">{t('player.goalShare')}</span>
						<span class="tv">{formatRate(summary.goal_share)}</span>
						<span class="ts">
							{t('player.shareOf', { value: goals, total: summary.scorer_team_goals })}
						</span>
					</div>
					{#if showAssists}
						<div class="pstat">
							<span class="tl">{t('ranking.assists')}</span>
							<span class="tv">{summary.assists}</span>
							<span class="ts">
								{t('player.perMatch', { value: formatNumber(summary.assists_per_match) })}
							</span>
							<span class="ts">{t('player.contributions')}: {summary.contributions}</span>
						</div>
						<div class="pstat">
							<span class="tl">{t('player.assistShare')}</span>
							<span class="tv">{formatRate(summary.assist_share)}</span>
							<span class="ts">
								{t('player.shareOf', { value: summary.assists, total: summary.assist_team_goals })}
							</span>
						</div>
					{/if}
				</section>
			{/if}
			<section class="sgroup" style:--cols={3}>
				<h3 class="gtitle">{t('player.honours')}</h3>
				<div class="pstat">
					<span class="tl">{t('ranking.titles')}</span>
					<span class="tv">{summary.titles}</span>
					<span class="ts">{formatRate(summary.title_rate)}</span>
				</div>
				<div class="pstat">
					<span class="tl">{t('ranking.streak')}</span>
					<span class="tv">{summary.title_streak}</span>
					<span class="ts">
						{t('player.bestStreak', { count: summary.best_title_streak })}
					</span>
				</div>
				<div class="pstat">
					<span class="tl">{t('ranking.mvp')}</span>
					<span class="tv">{summary.mvp_count}</span>
				</div>
			</section>
			{#if keeper}
				<section class="sgroup" style:--cols={2}>
					<h3 class="gtitle">{t('player.inGoal')}</h3>
					<div class="pstat">
						<span class="tl">{t('goalkeepers.matches')}</span>
						<span class="tv">{keeper.matches}</span>
						<span class="ts">{t('common.days', { count: keeper.matchdays })}</span>
					</div>
					<div class="pstat">
						<span class="tl">{t('player.goalsConceded')}</span>
						<span class="tv">{keeper.goals_conceded}</span>
						<span class="ts">
							{t('player.perMatch', { value: formatNumber(keeper.goals_conceded_per_match) })}
						</span>
					</div>
					<div class="pstat">
						<span class="tl">{t('player.cleanSheets')}</span>
						<span class="tv">{keeper.clean_sheets}</span>
						<span class="ts">{formatRate(keeper.clean_sheet_rate)}</span>
						<span class="ts">
							{t('player.cleanSheetRun', { count: keeper.best_clean_sheet_streak })}
						</span>
					</div>
					<div class="pstat">
						<span class="tl">{t('player.inGoalWinRate')}</span>
						<span class="tv">{formatRate(keeper.win_rate)}</span>
						<span class="ts">
							{t('player.recordValue', {
								wins: keeper.wins,
								draws: keeper.draws,
								losses: keeper.losses
							})}
						</span>
					</div>
				</section>
			{/if}
		</div>

		<PlayerCharts
			playerId={detail.player_id}
			playerName={detail.name}
			{evolution}
			history={detail.history}
		/>

		<div class="tables">
			<div class="pairs">
				<PairList
					rows={detail.partners}
					counts={detail.partners_by_matchdays}
					noun="partners"
					title={t('player.partners')}
					rateLabel={t('player.rateTogether')}
					rateWithoutLabel={t('player.rateWithout')}
					peerLabel={t('player.teammate')}
					{minMatchdays}
					{onMinMatchdays}
					{playerHref}
				/>
				<PairList
					rows={detail.opponents}
					counts={detail.opponents_by_matchdays}
					noun="opponents"
					title={t('player.opponents')}
					rateLabel={t('player.rateAgainst')}
					rateWithoutLabel={t('player.rateAgainstWithout')}
					peerLabel={t('player.opponent')}
					{minMatchdays}
					{onMinMatchdays}
					{playerHref}
				/>
			</div>

			<section class="card flex flex-col gap-3 bg-base-100 p-5">
				<h3 class="font-semibold">{t('player.history')}</h3>
				<div class="scroll">
					<table class="table table-sm">
						<thead>
							<tr>
								<th class="pin">{t('day.date')}</th>
								<th class="num early">{t('ranking.winRate')}</th>
								<th>{t('standings.team')}</th>
								<th class="num">{t('player.position')}</th>
								<th class="num">{t('standings.played')}</th>
								<th class="num">{t('standings.wins')}</th>
								<th class="num">{t('standings.draws')}</th>
								<th class="num">{t('standings.losses')}</th>
								<th class="num late">{t('ranking.winRate')}</th>
								{#if showGoals}<th class="num">{t('ranking.goals')}</th>{/if}
								{#if showAssists}<th class="num">{t('ranking.assists')}</th>{/if}
							</tr>
						</thead>
						<tbody>
							{#each detail.history as row (row.matchday_id)}
								<tr>
									<td class="pin whitespace-nowrap">
										{formatShortDate(row.date)}
										{#if row.mvp}
											<span class="tag mvp" title={t('player.mvpBadge')}>
												<Icon name="star" class="size-3" />
											</span>
										{/if}
										{#if row.single_match}
											<span class="badge badge-soft badge-primary badge-xs">
												{t('player.singleMatchBadge')}
											</span>
										{/if}
									</td>
									<td class="num rate early">{formatRate(row.win_rate)}</td>
									<td class="font-medium">
										{teamName(row.team_name)}
										{#if row.champion}
											<span class="tag champ" title={t('player.championBadge')}>
												<Icon name="trophy" class="size-3" />
											</span>
										{/if}
									</td>
									<td class="num muted">
										{t('player.positionOf', { position: row.position, teams: row.teams })}
									</td>
									<td class="num">{row.played}</td>
									<td class="num">{row.wins}</td>
									<td class="num">{row.draws}</td>
									<td class="num">{row.losses}</td>
									<td class="num rate late">{formatRate(row.win_rate)}</td>
									{#if showGoals}<td class="num">{row.goals ?? '—'}</td>{/if}
									{#if showAssists}<td class="num">{row.assists ?? '—'}</td>{/if}
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			</section>
		</div>
	{/if}
</div>

<style>
	.profile {
		display: flex;
		flex-direction: column;
		gap: 16px;
	}
	.groups {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr));
		gap: 12px;
	}
	.sgroup {
		display: grid;
		grid-template-columns: repeat(var(--cols), minmax(0, 1fr));
		align-content: start;
		gap: 12px 16px;
		padding: 14px 16px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-box);
		background: var(--color-base-100);
	}
	.gtitle {
		grid-column: 1 / -1;
		font-size: 0.86rem;
		font-weight: 600;
	}
	.pstat,
	.fcell {
		display: flex;
		flex-direction: column;
		gap: 2px;
		min-width: 0;
	}
	.form {
		display: flex;
		flex-wrap: wrap;
		gap: 12px 32px;
	}
	.fline {
		display: flex;
		align-items: center;
		gap: 10px;
	}
	.tl {
		font-size: 0.66rem;
		font-weight: 500;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.tv {
		font-size: 1.35rem;
		font-weight: 600;
		letter-spacing: -0.02em;
		font-variant-numeric: tabular-nums;
	}
	.tv.record {
		font-size: 1.1rem;
		line-height: 2.1rem;
		white-space: nowrap;
	}
	.ts {
		font-size: 0.72rem;
		color: var(--ink-muted);
		font-variant-numeric: tabular-nums;
	}
	.ts.strong {
		font-size: 0.85rem;
		font-weight: 600;
		color: var(--color-base-content);
	}
	.tables {
		display: grid;
		grid-template-columns: repeat(auto-fit, var(--split-track));
		align-items: start;
		gap: 16px;
	}
	.tables > * {
		min-width: 0;
	}
	.pairs {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(460px, 100%), 1fr));
		gap: 16px;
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
	}
	.muted {
		color: var(--ink-muted);
	}
	.rate {
		font-weight: 600;
		color: var(--ink-primary);
	}
	.tag {
		display: inline-flex;
		align-items: center;
		margin-left: 4px;
	}
	.tag.champ {
		color: var(--ink-primary);
	}
	.tag.mvp {
		color: var(--ink-warning);
	}
</style>
