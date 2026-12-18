<script>
	import { Modal, SegmentedControl } from '@viniaraujo68/plinth/components';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { formatMatchdayDate } from '$lib/format.svelte.js';
	import { matchdayMessage } from '$lib/share.js';
	import { t, teamName } from '$lib/i18n.svelte.js';
	import { teamColor } from '$lib/teamColor.js';
	import Icon from './Icon.svelte';
	import MatchRow from './MatchRow.svelte';
	import Pitch from './Pitch.svelte';
	import StandingsTable from './StandingsTable.svelte';
	import TeamCrest from './TeamCrest.svelte';

	/**
	 * @type {{
	 *   matchday: import('$lib/types.js').Matchday,
	 *   editable?: boolean,
	 *   open?: boolean,
	 *   showMismatch?: boolean,
	 *   playerHref?: (playerId: number) => string,
	 *   photoUrl?: (playerId: number, version: string|null) => string|null,
	 *   groupName?: string,
	 *   shareLink?: string,
	 *   onEdit?: (m: import('$lib/types.js').Matchday) => void,
	 *   onDelete?: (m: import('$lib/types.js').Matchday) => void
	 * }}
	 */
	let {
		matchday,
		editable = false,
		open = false,
		showMismatch = true,
		playerHref,
		photoUrl,
		groupName = '',
		shareLink = '',
		onEdit,
		onDelete
	} = $props();

	const tracking = $derived({
		trackScorers:
			matchday.tracking_level !== 'score' ||
			matchday.matches.some((match) => match.goals.length > 0),
		trackAssists: matchday.tracking_level === 'assists' || matchday.total_assists > 0
	});

	// svelte-ignore state_referenced_locally
	let expanded = $state(open);

	const champion = $derived(
		matchday.standings.find((s) => s.team_id === matchday.champion_team_id) ?? null
	);
	const topScorer = $derived(matchday.top_scorers[0] ?? null);
	const topScorers = $derived(
		topScorer ? matchday.top_scorers.filter((s) => s.goals === topScorer.goals) : []
	);
	const topAssister = $derived(matchday.top_assisters[0] ?? null);
	const topAssisters = $derived(
		topAssister
			? matchday.top_assisters.filter((s) => s.assists === topAssister.assists)
			: []
	);

	const teamColors = $derived(
		new Map(matchday.standings.map((s) => [s.team_id, s.color ?? '']))
	);

	let lineupsOpen = $state(false);
	let lineupTeam = $state(/** @type {number|null} */ (null));
	const shownLineup = $derived(lineupTeam ?? matchday.standings[0]?.team_id ?? null);
	const lineupOptions = $derived(
		matchday.standings.map((row) => ({ id: String(row.team_id), label: teamName(row.name) }))
	);

	/** @param {(goal: import('$lib/types.js').Goal) => number|null} pick */
	const countBy = (pick) => {
		/** @type {Map<number, number>} */
		const counts = new Map();
		for (const match of matchday.matches) {
			for (const goal of match.goals) {
				const playerId = pick(goal);
				if (playerId !== null) counts.set(playerId, (counts.get(playerId) ?? 0) + 1);
			}
		}
		return counts;
	};
	const goalCounts = $derived(countBy((goal) => (goal.own_goal ? null : goal.player_id)));
	const assistCounts = $derived(countBy((goal) => goal.assist_player_id ?? null));

	/** @param {import('$lib/types.js').Standing} row */
	const pitchPlayers = (row) =>
		row.members.map((member) => ({
			id: member.player_id,
			name: member.name,
			line: member.line,
			position: member.position,
			keeper: member.goalkeeper,
			photoUrl: photoUrl?.(member.player_id, member.photo_version) ?? null,
			href: playerHref?.(member.player_id),
			goals: tracking.trackScorers ? goalCounts.get(member.player_id) : 0,
			assists: tracking.trackAssists ? assistCounts.get(member.player_id) : 0
		}));

	let copyModal = $state(/** @type {Modal|undefined} */ (undefined));
	let manualText = $state('');

	async function copyAsText() {
		const text = matchdayMessage(matchday, {
			groupName,
			link: shareLink
		});
		try {
			await navigator.clipboard.writeText(text);
			toast.success(t('share.copied'));
		} catch {
			manualText = text;
			copyModal?.show();
		}
	}

	/**
	 * @param {import('$lib/types.js').Match} match
	 * @param {number} teamId
	 */
	function changesOf(match, teamId) {
		return (match.lineup_changes ?? [])
			.filter((c) => c.team_id === teamId && c.kind !== 'goalkeeper')
			.map((c) => ({
				key: c.player_id,
				player: c.player_name,
				kind: /** @type {'in'|'out'} */ (c.kind)
			}));
	}

	/**
	 * @param {import('$lib/types.js').Match} match
	 * @param {number} teamId
	 */
	function keeperOf(match, teamId) {
		return (
			(match.lineup_changes ?? []).find((c) => c.team_id === teamId && c.kind === 'goalkeeper')
				?.player_name ?? null
		);
	}

	/**
	 * @param {import('$lib/types.js').Match} match
	 * @param {number} teamId
	 */
	function goalsOf(match, teamId) {
		return match.goals
			.filter((g) => g.team_id === teamId)
			.map((g) => ({
				key: g.id,
				player: g.player_name,
				assist: g.assist_name,
				ownGoal: g.own_goal
			}));
	}
</script>

<article class="card bg-base-100 p-4">
	<header class="head">
		<div class="head-main">
			<h3 class="date">{formatMatchdayDate(matchday.date)}</h3>
			<div class="chips">
				{#if matchday.venue_name}
					<span class="badge badge-soft badge-sm venue" title={matchday.venue_name}>
						<Icon name="venue" class="size-[1em] shrink-0" />
						<span class="venue-name">{matchday.venue_name}</span>
					</span>
				{/if}
				{#if matchday.single_match}
					<span class="badge badge-soft badge-primary badge-sm">{t('day.singleMatch')}</span>
				{:else}
					<span class="badge badge-soft badge-sm">
						{t('day.matchCount', { count: matchday.matches.length })}
					</span>
				{/if}
				<span class="badge badge-soft badge-sm">
					{t('day.totalGoals', { count: matchday.total_goals })}
				</span>
				{#if tracking.trackAssists && matchday.total_assists > 0}
					<span class="badge badge-soft badge-sm">
						{t('day.totalAssists', { count: matchday.total_assists })}
					</span>
				{/if}
				{#if showMismatch && matchday.goal_mismatch}
					<span class="badge badge-soft badge-warning badge-sm" title={t('day.goalMismatch')}>
						<Icon name="warning" />
						{t('day.mismatchChip')}
					</span>
				{/if}
			</div>
		</div>
		<div class="actions">
			<button
				class="btn btn-ghost btn-sm btn-square hit-44"
				aria-label={t('share.copy')}
				title={t('share.copy')}
				onclick={copyAsText}
			>
				<Icon name="copy" class="size-4" />
			</button>
			{#if editable}
				<button
					class="btn btn-ghost btn-sm btn-square hit-44"
					aria-label={t('common.edit')}
					onclick={() => onEdit?.(matchday)}
				>
					<Icon name="edit" class="size-4" />
				</button>
				<button
					class="btn btn-ghost btn-sm btn-square hit-44"
					aria-label={t('common.delete')}
					onclick={() => onDelete?.(matchday)}
				>
					<Icon name="trash" class="size-4" />
				</button>
			{/if}
		</div>
	</header>

	<div class="highlights">
		<div class="hl">
			<span class="hl-label">{t('day.champion')}</span>
			{#if champion}
				<span class="hl-value"><Icon name="trophy" class="size-4 shrink-0" />{teamName(champion.name)}</span>
			{:else}
				<span class="hl-value muted">{t('day.noChampion')}</span>
			{/if}
		</div>
		{#if tracking.trackScorers}
		<div class="hl">
			<span class="hl-label">{t('day.topScorer')}</span>
			{#if topScorers.length}
				<span class="hl-value">
					<Icon name="ball" class="size-4 shrink-0" />
					<span>
						{topScorers.map((s) => s.name).join(', ')}
						<span class="muted nowrap">({topScorer?.goals})</span>
					</span>
				</span>
			{:else}
				<span class="hl-value muted">—</span>
			{/if}
		</div>
		{/if}
		{#if tracking.trackAssists && topAssisters.length}
			<div class="hl">
				<span class="hl-label">{t('day.topAssister')}</span>
				<span class="hl-value">
					<Icon name="players" class="size-4 shrink-0" />
					<span>
						{topAssisters.map((s) => s.name).join(', ')}
						<span class="muted nowrap">({topAssister?.assists})</span>
					</span>
				</span>
			</div>
		{/if}
		<div class="hl">
			<span class="hl-label">{t('day.mvp')}</span>
			{#if matchday.mvp_name}
				<span class="hl-value"><Icon name="star" class="size-4 shrink-0" />{matchday.mvp_name}</span>
			{:else}
				<span class="hl-value muted">{t('day.noMvp')}</span>
			{/if}
		</div>
	</div>

	<button
		type="button"
		class="expander"
		aria-expanded={expanded}
		onclick={() => (expanded = !expanded)}
	>
		<span>{expanded ? t('day.hideDetails') : t('day.showDetails')}</span>
		<span class="caret" class:open={expanded}><Icon name="chevron" class="size-4" /></span>
	</button>

	{#if expanded}
		<div class="body">
			<StandingsTable
				standings={matchday.standings}
				championTeamId={matchday.champion_team_id}
			/>

			<div class="lineups-block">
				<button
					type="button"
					class="expander lineups-toggle"
					aria-expanded={lineupsOpen}
					onclick={() => (lineupsOpen = !lineupsOpen)}
				>
					<span>{t('day.lineups')}</span>
					<span class="caret" class:open={lineupsOpen}><Icon name="chevron" class="size-4" /></span>
				</button>
				{#if lineupsOpen}
					<div class="lineup-pick">
						<SegmentedControl
							options={lineupOptions}
							value={String(shownLineup)}
							label={t('day.lineups')}
							size="sm"
							class="touch"
							onchange={(id) => (lineupTeam = Number(id))}
						/>
					</div>
					<div class="lineups">
						{#each matchday.standings as row (row.team_id)}
							<section class="lineup" class:picked={row.team_id === shownLineup}>
								<h4 class="lineup-team">
									<TeamCrest name={teamName(row.name)} color={row.color} class="size-4 shrink-0" />
									{teamName(row.name)}
								</h4>
								<Pitch players={pitchPlayers(row)} color={teamColor(row.name, row.color)} />
							</section>
						{/each}
					</div>
				{/if}
			</div>

			<div class="matches">
				{#each matchday.matches as match (match.id)}
					<MatchRow
						homeName={match.home_team_name}
						awayName={match.away_team_name}
						homeScore={match.home_score}
						awayScore={match.away_score}
						homeColor={teamColors.get(match.home_team_id) ?? ''}
						awayColor={teamColors.get(match.away_team_id) ?? ''}
						homeGoals={goalsOf(match, match.home_team_id)}
						awayGoals={goalsOf(match, match.away_team_id)}
						homeChanges={changesOf(match, match.home_team_id)}
						awayChanges={changesOf(match, match.away_team_id)}
						homeKeeper={keeperOf(match, match.home_team_id)}
						awayKeeper={keeperOf(match, match.away_team_id)}
						showGoals={tracking.trackScorers}
						showAssist={tracking.trackAssists}
					/>
				{/each}
				{#if matchday.matches.length === 0}
					<p class="empty">{t('day.noMatchesInDay')}</p>
				{/if}
			</div>

			{#if matchday.notes}
				<p class="notes">{matchday.notes}</p>
			{/if}
		</div>
	{/if}
</article>

<Modal bind:this={copyModal} title={t('share.copy')} closeLabel={t('common.close')} class="max-w-lg">
	<!-- svelte-ignore a11y_autofocus -->
	<textarea
		class="textarea h-72 w-full font-mono text-xs"
		readonly
		aria-label={t('share.copy')}
		value={manualText}
		autofocus
		onfocus={(event) => event.currentTarget.select()}
	></textarea>
</Modal>

<style>
	.head {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 10px;
	}
	.head-main {
		display: flex;
		flex-direction: column;
		gap: 7px;
		min-width: 0;
	}
	.date {
		font-weight: 600;
		font-size: 1.02rem;
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		min-width: 0;
	}
	.venue {
		max-width: 100%;
		min-width: 0;
	}
	.venue-name {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.actions {
		display: flex;
		gap: 2px;
		flex: none;
	}
	.highlights {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
		gap: 10px;
		margin-top: 14px;
	}
	.hl {
		display: flex;
		flex-direction: column;
		gap: 2px;
		min-width: 0;
	}
	.hl-label {
		font-size: 0.64rem;
		font-weight: 500;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.hl-value {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		font-weight: 600;
		font-size: 0.92rem;
		overflow-wrap: anywhere;
	}
	.muted {
		color: var(--ink-muted);
		font-weight: 400;
	}
	.nowrap {
		white-space: nowrap;
	}
	.expander {
		display: flex;
		align-items: center;
		justify-content: space-between;
		width: 100%;
		min-height: 40px;
		margin-top: 12px;
		padding-top: 10px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 10%, transparent);
		background: none;
		border-left: 0;
		border-right: 0;
		border-bottom: 0;
		color: var(--ink-muted);
		font: inherit;
		font-size: 0.78rem;
		font-weight: 600;
		letter-spacing: 0.02em;
		text-transform: uppercase;
		cursor: pointer;
	}
	.expander:hover {
		color: var(--color-base-content);
	}
	.caret {
		display: inline-flex;
		transition: transform 0.15s ease;
	}
	.caret.open {
		transform: rotate(180deg);
	}
	.body {
		display: flex;
		flex-direction: column;
		gap: 16px;
		margin-top: 12px;
	}
	.lineups-block {
		display: flex;
		flex-direction: column;
		gap: 10px;
	}
	.lineups-toggle {
		margin-top: 0;
	}
	.lineups {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(270px, 1fr));
		gap: 16px;
	}
	.lineup {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.lineup-pick {
		display: none;
	}
	.lineup-team {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-size: 0.86rem;
		font-weight: 700;
	}
	.matches {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.empty {
		padding: 16px 0;
		text-align: center;
		color: var(--ink-muted);
		font-size: 0.86rem;
	}
	.notes {
		font-size: 0.82rem;
		color: var(--ink-muted);
		white-space: pre-wrap;
	}
	@media (max-width: 640px) {
		.lineup-pick {
			display: block;
		}
		.lineup:not(.picked) {
			display: none;
		}
		.lineup-team {
			display: none;
		}
	}
</style>
