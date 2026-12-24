<script>
	import { Combobox, Dropdown, Select } from '@viniaraujo68/plinth/components';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import {
		GOALKEEPER,
		fixedKeeperPlays,
		goalkeeperOf,
		keeperAvailable,
		rotatingSides
	} from '$lib/goalkeepers.js';
	import { creditedSide, matchTeamOf, scoreOf, setScore } from '$lib/matchDraft.js';
	import GoalMark from './GoalMark.svelte';
	import Icon from './Icon.svelte';
	import TeamCrest from './TeamCrest.svelte';

	/** @typedef {import('$lib/matchDraft.js').GoalDraft} GoalDraft */
	/** @typedef {import('$lib/matchDraft.js').MatchDraft} MatchDraft */
	/** @typedef {import('$lib/matchDraft.js').LineupChangeDraft} LineupChangeDraft */

	/**
	 * @type {{
	 *   editor: import('$lib/matchdayEditor.svelte.js').MatchdayEditor,
	 *   match: MatchDraft,
	 *   index: number
	 * }}
	 */
	let { editor, match, index } = $props();

	let menu = $state(/** @type {Dropdown|undefined} */ (undefined));

	function keeperOptions() {
		return editor.rotatingKeepers
			.filter((id) => keeperAvailable(match, id, editor.keeperSetup))
			.map((id) => ({ value: String(id), label: editor.nameById.get(id) ?? '?' }));
	}

	/** @param {number} team */
	function fixedKeeperName(team) {
		const keeper = editor.fixedKeepers[team];
		return keeper == null ? '?' : (editor.nameById.get(keeper) ?? '?');
	}

	function showsKeepers() {
		return editor.rotatingKeepers.length > 0 && rotatingSides(match, editor.keeperSetup).length > 0;
	}

	function keeperRow() {
		return index === 0 && showsKeepers();
	}

	const chips = $derived(
		keeperRow() ? match.lineupChanges.filter((c) => c.kind !== GOALKEEPER) : match.lineupChanges
	);

	/** @param {'home'|'away'} side @param {HTMLInputElement} input @param {boolean} commit */
	function typeScore(side, input, commit) {
		if (input.value !== '') setScore(match, side, Number(input.value));
		if (commit) input.value = String(scoreOf(match, side));
	}

	/** @param {GoalDraft} goal */
	function assistOptions(goal) {
		const team = matchTeamOf(match, goal.playerId, editor.teamOf);
		if (team === undefined) return [];
		return sidePlayers(team).filter((player) => player.id !== goal.playerId);
	}

	/** @param {number[]} ids */
	function namedPlayers(ids) {
		return ids
			.map((id) => ({ id, name: editor.nameById.get(id) ?? '?' }))
			.sort((a, b) => a.name.localeCompare(b.name, localeTag()));
	}

	/** @param {number} team */
	function teamPlayers(team) {
		return namedPlayers(editor.teams[team]?.playerIds ?? []);
	}

	/** @param {number} team */
	function sidePlayers(team) {
		return namedPlayers([
			...(editor.teams[team]?.playerIds ?? []).filter((id) => !editor.leftOut(match, id)),
			...match.lineupChanges
				.filter((c) => c.kind !== 'out' && c.team === team)
				.map((c) => c.playerId)
		]);
	}

	/** @param {LineupChangeDraft} change */
	function lineupChangeLabel(change) {
		const name = editor.nameById.get(change.playerId) ?? '?';
		if (change.kind === GOALKEEPER) return name;
		return `${change.kind === 'in' ? '+' : '−'}${name}`;
	}

	/** @param {LineupChangeDraft} change */
	function lineupChangeTitle(change) {
		const name = editor.nameById.get(change.playerId) ?? '?';
		if (change.kind === GOALKEEPER) return t('day.keptGoal', { name });
		return t(change.kind === 'in' ? 'day.completedTeam' : 'day.satOut', { name });
	}

	/** @param {LineupChangeDraft} change */
	function staleLabel(change) {
		const name = editor.nameById.get(change.playerId) ?? '?';
		return t(change.kind === GOALKEEPER ? 'day.goalkeeperStale' : 'day.lineupStale', { name });
	}

	function completerOptions() {
		const changed = new Set(match.lineupChanges.map((c) => c.playerId));
		return editor.rosterPlayers
			.filter((p) => !changed.has(p.id))
			.map((p) => ({ player: p, team: editor.assigned.get(p.id) }))
			.filter(({ team }) => team !== match.home && team !== match.away)
			.sort(
				(a, b) =>
					Number(a.team === undefined) - Number(b.team === undefined) ||
					a.player.name.localeCompare(b.player.name, localeTag())
			)
			.map(({ player, team }) => ({
				value: String(player.id),
				label:
					team === undefined
						? player.name
						: t('common.withNote', { label: player.name, note: editor.teamLabel(team) })
			}));
	}

	/** @param {number} team */
	function replacedOptions(team) {
		return teamPlayers(team)
			.filter((player) => !editor.leftOut(match, player.id))
			.map((player) => ({ value: String(player.id), label: player.name }));
	}

	function openLineup() {
		menu?.close();
		editor.openLineup(index);
	}

	/** @param {number} playerId */
	function goalsBy(playerId) {
		return match.goals.filter((g) => g.playerId === playerId).length;
	}
</script>

{#snippet scoreStepper(/** @type {'home'|'away'} */ side)}
	<div class="stepper {side}-score">
		<button
			type="button"
			class="stepbtn"
			aria-label="-"
			onclick={() => editor.bumpScore(index, side, -1)}>−</button
		>
		<input
			class="scoreinput"
			type="number"
			min="0"
			max="99"
			inputmode="numeric"
			value={scoreOf(match, side)}
			oninput={(event) => typeScore(side, event.currentTarget, false)}
			onchange={(event) => typeScore(side, event.currentTarget, true)}
			aria-label={t(side === 'home' ? 'standings.goalsFor' : 'standings.goalsAgainst')}
		/>
		<button
			type="button"
			class="stepbtn"
			aria-label="+"
			onclick={() => editor.bumpScore(index, side, 1)}>+</button
		>
	</div>
{/snippet}
{#snippet keeperPick(/** @type {number} */ team)}
	{@const keeper = goalkeeperOf(match, team)}
	<span class="gkpick">
		<Icon name="glove" class="size-4 shrink-0 text-[var(--ink-muted)]" />
		{#if fixedKeeperPlays(match, team, editor.keeperSetup)}
			<span class="gkfixed">{t('day.goalkeeperFixedNote', { name: fixedKeeperName(team) })}</span>
		{:else}
			<Select
				options={keeperOptions()}
				value={keeper === null ? null : String(keeper)}
				placeholder={t('day.noGoalkeeper')}
				clearable={keeper !== null}
				clearLabel={t('common.remove')}
				aria-label={t('day.goalkeeperOf', { team: editor.teamLabel(team) })}
				onchange={(value) => editor.setMatchKeeper(index, team, value)}
				class="min-w-0 flex-1"
			/>
		{/if}
	</span>
{/snippet}
{#snippet fixableWarning(
	/** @type {string} */ text,
	/** @type {string} */ fixLabel,
	/** @type {() => void} */ onfix,
)}
	<p class="flex w-full items-start gap-2 text-xs text-[var(--ink-warning)]">
		<Icon name="warning" class="size-4 shrink-0" />
		<span>
			{text}
			<button type="button" class="btn btn-soft btn-error btn-xs hit-44 ml-1" onclick={onfix}>
				{fixLabel}
			</button>
		</span>
	</p>
{/snippet}

<div class="match" class:warn={editor.mismatched(match)} id="match-{index}">
	<div class="mtop">
		<span class="mlabel">{t('day.matchNumber', { n: index + 1 })}</span>
		<span class="flex items-center gap-1">
			<button
				type="button"
				class="btn btn-ghost btn-sm hit-44"
				aria-expanded="true"
				onclick={() => editor.toggleMatch(index)}
			>
				{t('day.collapseMatch')}
			</button>
			{#if match.home !== match.away}
				<span class="mmenu">
					<Dropdown
						bind:this={menu}
						class="mmenu-trigger hit-44"
						aria-label={t('day.matchMenu', { n: index + 1 })}
						panelClass="menu w-60 rounded-box border border-base-content/10 bg-base-100 p-2 shadow-lg"
					>
						<Icon name="more" class="size-4" />
						{#snippet content()}
							<li>
								<button type="button" onclick={openLineup}>
									<Icon name="players" class="size-4" />
									{t('day.lineupMenuItem')}
								</button>
							</li>
						{/snippet}
					</Dropdown>
				</span>
			{/if}
			<button
				type="button"
				class="mx hit-44"
				aria-label={t('day.removeMatch')}
				onclick={() => editor.removeMatch(index)}
			>
				<Icon name="close" class="size-4" />
			</button>
		</span>
	</div>
	<div class="mrow">
		<select
			class="select select-sm tsel home-team"
			bind:value={() => match.home, (team) => editor.setMatchTeam(index, 'home', team)}
		>
			{#each editor.teams as _team, i (i)}
				<option value={i}>{editor.teamLabel(i)}</option>
			{/each}
		</select>

		{@render scoreStepper('home')}

		<span class="xsep">x</span>

		{@render scoreStepper('away')}

		<select
			class="select select-sm tsel away-team"
			bind:value={() => match.away, (team) => editor.setMatchTeam(index, 'away', team)}
		>
			{#each editor.teams as _team, i (i)}
				<option value={i}>{editor.teamLabel(i)}</option>
			{/each}
		</select>
	</div>

	{#if keeperRow()}
		<div class="gkrow">
			{@render keeperPick(match.home)}
			{@render keeperPick(match.away)}
		</div>
	{/if}
	{#snippet changeChip(/** @type {LineupChangeDraft} */ change)}
		{@const valid = editor.lineupChangeValid(match, change)}
		<button
			type="button"
			class="lchip"
			class:out={change.kind === 'out'}
			class:keeper={change.kind === GOALKEEPER}
			class:stale={!valid}
			title={valid ? lineupChangeTitle(change) : staleLabel(change)}
			onclick={openLineup}
		>
			{#if !valid}
				<Icon name="warning" class="size-3" />
			{:else if change.kind === GOALKEEPER}
				<Icon name="glove" class="size-3" />
			{/if}
			{lineupChangeLabel(change)}
		</button>
	{/snippet}
	{#if chips.length}
		<div class="lchips">
			{#each [match.home, match.away] as team, sideIndex (sideIndex)}
				<div class="lchipcol" class:away={sideIndex === 1}>
					{#each chips.filter((c) => c.team === team) as change (`${change.kind}:${change.playerId}`)}
						{@render changeChip(change)}
					{/each}
				</div>
			{/each}
			{#if chips.some((c) => c.team !== match.home && c.team !== match.away)}
				<div class="lchipcol wide">
					{#each chips.filter((c) => c.team !== match.home && c.team !== match.away) as change (`${change.kind}:${change.playerId}`)}
						{@render changeChip(change)}
					{/each}
				</div>
			{/if}
		</div>
	{/if}

	{#if editor.editingLineup === index && match.home !== match.away}
		<div class="goaledit">
			<div class="ge-head">
				<span class="ge-title">{t('day.lineupTitle', { n: index + 1 })}</span>
				<button
					type="button"
					class="btn btn-ghost btn-sm hit-44"
					onclick={() => (editor.editingLineup = null)}
				>
					{t('common.close')}
				</button>
			</div>

			{#each [match.home, match.away] as team, sideIndex (sideIndex)}
				{@const side = sideIndex === 0 ? 'home' : 'away'}
				{@const completers = match.lineupChanges.filter(
					(c) => c.kind === 'in' && c.team === team && editor.lineupChangeValid(match, c)
				)}
				<div class="lside">
					<span class="sidehead">
						<TeamCrest name={editor.teamLabel(team)} color={editor.teams[team]?.color} />
						{editor.teamLabel(team)}
					</span>

					{#if showsKeepers()}
						<span class="blabel">{t('day.goalkeeper')}</span>
						{@render keeperPick(team)}
					{/if}

					{#if teamPlayers(team).length}
						<span class="blabel">{t('day.leftOut')}</span>
						<div class="scorers">
							{#each teamPlayers(team) as player (player.id)}
								{@const out = editor.leftOut(match, player.id)}
								<button
									type="button"
									class="gchip"
									class:satout={out}
									aria-pressed={out}
									onclick={() => editor.toggleLeftOut(index, team, player.id)}
								>
									{player.name}
								</button>
							{/each}
						</div>
					{/if}

					<span class="blabel" id="completer-{index}-{side}">{t('day.completers')}</span>
					{#if completers.length}
						<div class="scorers">
							{#each completers as change (`${change.kind}:${change.playerId}`)}
								<span class="lchip">
									{lineupChangeLabel(change)}
									<button
										type="button"
										class="lchip-x hit-44"
										aria-label={t('day.removeLineupChange', {
											name: editor.nameById.get(change.playerId) ?? '?'
										})}
										onclick={() => editor.removeLineupChange(index, change.playerId)}
									>
										<Icon name="close" class="size-3" />
									</button>
								</span>
							{/each}
						</div>
					{/if}
					<div class="ladd">
						<Combobox
							options={completerOptions()}
							bind:value={
								() => editor.completerPick[side],
								(value) => (editor.completerPick[side] = value ?? null)
							}
							placeholder={t('day.completerSearch')}
							emptyLabel={t('day.completerNoMatch')}
							clearable={editor.completerPick[side] !== null}
							clearLabel={t('common.remove')}
							aria-labelledby="completer-{index}-{side}"
							class="min-w-0 flex-[2_1_12rem]"
						/>
						{#if editor.completerPick[side] !== null && replacedOptions(team).length}
							<Select
								options={replacedOptions(team)}
								bind:value={
									() => editor.replacedPick[side],
									(value) => (editor.replacedPick[side] = value ?? null)
								}
								placeholder={t('day.replacing')}
								clearable={editor.replacedPick[side] !== null}
								clearLabel={t('common.remove')}
								aria-label={t('day.replacingLabel')}
								class="min-w-0 flex-[1_1_9rem]"
							/>
						{/if}
						<button
							type="button"
							class="btn btn-sm btn-soft btn-primary"
							disabled={editor.completerPick[side] === null}
							onclick={() => editor.addCompleter(index, side)}
						>
							{t('common.add')}
						</button>
					</div>
				</div>
			{/each}

			{#each match.lineupChanges.filter((c) => !editor.lineupChangeValid(match, c)) as change (`${change.kind}:${change.playerId}`)}
				{@render fixableWarning(
					staleLabel(change),
					t('common.remove'),
					() => editor.removeLineupChange(index, change.playerId),
				)}
			{/each}
		</div>
	{/if}

	{#if match.home === match.away}
		<p class="mwarn">{t('day.sameTeamTwice')}</p>
	{:else if editor.trackScorers}
		{#snippet goalTag(/** @type {GoalDraft} */ goal, /** @type {number} */ goalIndex)}
			{@const open = editor.editingGoal?.match === index && editor.editingGoal?.goal === goalIndex}
			<button
				type="button"
				class="goaltag"
				class:own={goal.ownGoal}
				class:open
				aria-expanded={open}
				onclick={() => editor.openGoal(index, goalIndex)}
				title={t('day.editGoal', { name: editor.nameById.get(goal.playerId) ?? '?' })}
			>
				<GoalMark
					player={editor.nameById.get(goal.playerId) ?? '?'}
					assist={goal.assistId ? (editor.nameById.get(goal.assistId) ?? '?') : null}
					ownGoal={goal.ownGoal}
					showAssist={editor.trackAssists}
				/>
				<Icon name="chevron" class="size-3" />
			</button>
		{/snippet}
		{#if sidePlayers(match.home).length || sidePlayers(match.away).length}
			<div class="sides">
				{#each [match.home, match.away] as team, sideIndex (team)}
					{@const side = sideIndex === 0 ? 'home' : 'away'}
					<div class="sidecol">
						<span class="sidehead">
							<TeamCrest name={editor.teamLabel(team)} color={editor.teams[team]?.color} />
							{editor.teamLabel(team)}
						</span>
						<div class="scorers">
							{#each sidePlayers(team) as player (player.id)}
								{@const count = goalsBy(player.id)}
								<button
									type="button"
									class="gchip"
									class:has={count > 0}
									onclick={() => editor.addGoal(index, player.id)}
								>
									{player.name}
									{#if count > 0}<span class="gcount">{count}</span>{/if}
								</button>
							{/each}
						</div>
						{#if match.goals.some((goal) => creditedSide(match, goal, editor.teamOf) === side)}
							<div class="sidegoals">
								{#each match.goals as goal, goalIndex (goalIndex)}
									{#if creditedSide(match, goal, editor.teamOf) === side}
										{@render goalTag(goal, goalIndex)}
									{/if}
								{/each}
							</div>
						{/if}
					</div>
				{/each}
			</div>
		{/if}
		{#if editor.editingGoal?.match === index && match.goals[editor.editingGoal.goal]}
			{@const goalIndex = editor.editingGoal.goal}
			{@const goal = match.goals[goalIndex]}
			<div class="goaledit">
				<div class="ge-head">
					<span class="ge-title">
						{t('day.goalOf', { name: editor.nameById.get(goal.playerId) ?? '?' })}
					</span>
					<button
						type="button"
						class="btn btn-ghost btn-sm hit-44"
						onclick={() => (editor.editingGoal = null)}
					>
						{t('common.close')}
					</button>
				</div>

				<label class="check">
					<input
						type="checkbox"
						class="checkbox checkbox-sm"
						checked={goal.ownGoal}
						onchange={() => editor.toggleOwnGoal(index, goalIndex)}
					/>
					<span>{t('day.markOwnGoal')}</span>
				</label>

				{#if editor.trackAssists && !goal.ownGoal}
					<div class="block">
						<span class="blabel">{t('day.assist')}</span>
						<div class="scorers">
							<button
								type="button"
								class="gchip"
								class:has={goal.assistId === null}
								onclick={() => editor.setAssist(index, goalIndex, null)}
							>
								{t('day.noAssist')}
							</button>
							{#each assistOptions(goal) as option (option.id)}
								<button
									type="button"
									class="gchip"
									class:has={goal.assistId === option.id}
									onclick={() => editor.setAssist(index, goalIndex, option.id)}
								>
									{option.name}
								</button>
							{/each}
						</div>
					</div>
				{/if}

				<button
					type="button"
					class="btn btn-soft btn-error btn-sm self-start"
					onclick={() => editor.removeGoal(index, goalIndex)}
				>
					{t('day.removeGoal')}
				</button>
			</div>
		{/if}
	{/if}
	{#if match.home !== match.away}
		{#if match.goals.some((goal) => creditedSide(match, goal, editor.teamOf) === null)}
			<div class="goallist">
				{#each match.goals as goal, goalIndex (goalIndex)}
					{#if creditedSide(match, goal, editor.teamOf) === null}
						{@render fixableWarning(
							t(editor.leftOut(match, goal.playerId) ? 'day.goalLeftOut' : 'day.goalOffMatch', {
								name: editor.nameById.get(goal.playerId) ?? '?'
							}),
							t('day.removeGoal'),
							() => editor.removeGoal(index, goalIndex),
						)}
					{/if}
				{/each}
			</div>
		{/if}
		{#if match.goals.some((goal) => editor.fixableAssist(match, goal))}
			<div class="goallist">
				{#each match.goals as goal, goalIndex (goalIndex)}
					{#if editor.fixableAssist(match, goal)}
						{@render fixableWarning(
							t('day.assistOffSide', { name: editor.nameById.get(goal.assistId ?? 0) ?? '?' }),
							t('day.removeAssist'),
							() => editor.setAssist(index, goalIndex, null),
						)}
					{/if}
				{/each}
			</div>
		{/if}
	{/if}
</div>

<style>
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.match {
		display: flex;
		flex-direction: column;
		gap: 10px;
		padding: 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		border-radius: var(--radius-field);
	}
	.match.warn {
		border-color: color-mix(in oklch, var(--color-warning) 55%, transparent);
	}
	.mtop {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		margin: -4px -4px -4px 0;
	}
	.mlabel {
		font-size: 0.72rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.sides {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px;
	}
	.sidecol {
		display: flex;
		flex-direction: column;
		gap: 6px;
		min-width: 0;
	}
	.sidecol + .sidecol {
		padding-left: 12px;
		border-left: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.sidehead {
		display: flex;
		align-items: center;
		gap: 6px;
		font-size: 0.72rem;
		font-weight: 700;
		color: var(--ink-muted);
	}
	.mrow {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
		grid-template-areas:
			'home-team . away-team'
			'home-score sep away-score';
		align-items: center;
		gap: 8px 6px;
	}
	.home-team {
		grid-area: home-team;
	}
	.away-team {
		grid-area: away-team;
	}
	.home-score {
		grid-area: home-score;
		justify-self: center;
	}
	.away-score {
		grid-area: away-score;
		justify-self: center;
	}
	.mrow .xsep {
		grid-area: sep;
	}
	.tsel {
		width: 100%;
		min-width: 0;
	}
	@media (min-width: 640px) {
		.mrow {
			grid-template-columns: minmax(0, 1fr) auto auto auto minmax(0, 1fr);
			grid-template-areas: 'home-team home-score sep away-score away-team';
		}
	}
	.stepper {
		display: inline-flex;
		align-items: center;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
	}
	.stepbtn {
		width: 32px;
		min-height: 36px;
		background: color-mix(in oklch, var(--color-base-content) 5%, transparent);
		border: 0;
		color: var(--color-base-content);
		font-size: 1rem;
		line-height: 1;
		cursor: pointer;
	}
	.stepbtn:hover {
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
	}
	.scoreinput {
		width: 42px;
		min-height: 36px;
		border: 0;
		background: transparent;
		color: inherit;
		font: inherit;
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		text-align: center;
		-moz-appearance: textfield;
		appearance: textfield;
	}
	.scoreinput::-webkit-outer-spin-button,
	.scoreinput::-webkit-inner-spin-button {
		-webkit-appearance: none;
		margin: 0;
	}
	.xsep {
		color: var(--ink-muted);
		font-size: 0.8rem;
	}
	.mx {
		display: grid;
		place-items: center;
		width: 32px;
		min-height: 36px;
		margin-left: auto;
		background: none;
		border: 0;
		border-radius: var(--radius-field);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.mx:hover {
		color: var(--color-error);
	}
	.mmenu {
		display: contents;
	}
	.mmenu :global(.mmenu-trigger) {
		display: grid;
		place-items: center;
		width: 32px;
		min-height: 36px;
		background: none;
		border: 0;
		border-radius: var(--radius-field);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.mmenu :global(.mmenu-trigger:hover),
	.mmenu :global(.mmenu-trigger[aria-expanded='true']) {
		color: var(--color-base-content);
	}
	.scorers {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
	}
	.gchip {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		min-height: 32px;
		padding: 4px 10px;
		border: 1px dashed color-mix(in oklch, var(--color-base-content) 22%, transparent);
		border-radius: var(--radius-field);
		background: none;
		color: var(--ink-muted);
		font-size: 0.78rem;
		cursor: pointer;
	}
	.gchip:hover {
		color: var(--color-base-content);
		border-color: var(--color-primary);
	}
	.gchip.has {
		border-style: solid;
		color: var(--color-base-content);
	}
	.gcount {
		display: inline-grid;
		place-items: center;
		min-width: 1.35em;
		height: 1.35em;
		border-radius: 999px;
		background: var(--color-primary);
		color: var(--color-primary-content);
		font-size: 0.66rem;
		font-weight: 700;
	}
	.goallist {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		padding-top: 8px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.sidegoals {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		padding-top: 8px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.goaltag {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		min-height: 36px;
		padding: 3px 11px;
		border: 0;
		border-radius: 999px;
		background: color-mix(in oklch, var(--color-primary) 14%, transparent);
		color: var(--ink-primary);
		font-size: 0.74rem;
		font-weight: 600;
		cursor: pointer;
	}
	.goaltag.own {
		background: color-mix(in oklch, var(--color-warning) 18%, transparent);
		color: var(--ink-warning);
	}
	.goaltag.open {
		outline: 2px solid var(--color-primary);
		outline-offset: 1px;
	}
	.goaledit {
		display: flex;
		flex-direction: column;
		gap: 10px;
		margin-top: 4px;
		padding: 12px;
		border: 1px solid color-mix(in oklch, var(--color-primary) 40%, transparent);
		border-radius: var(--radius-field);
		background: color-mix(in oklch, var(--color-primary) 6%, transparent);
	}
	.ge-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
	}
	.ge-title {
		font-weight: 700;
		font-size: 0.86rem;
	}
	.check {
		display: flex;
		align-items: center;
		gap: 10px;
		min-height: 44px;
		font-size: 0.84rem;
		cursor: pointer;
	}
	.mwarn {
		font-size: 0.76rem;
		color: var(--color-error);
	}
	.lchips {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 5px 12px;
	}
	.lchipcol {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		min-width: 0;
	}
	.lchipcol.away {
		justify-content: flex-end;
	}
	.lchipcol.wide {
		grid-column: 1 / -1;
	}
	.lchip {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		min-height: 28px;
		padding: 2px 9px;
		border: 0;
		border-radius: 999px;
		background: color-mix(in oklch, var(--color-base-content) 8%, transparent);
		color: var(--color-base-content);
		font: inherit;
		font-size: 0.74rem;
		font-weight: 600;
		cursor: pointer;
	}
	span.lchip {
		cursor: default;
		padding-right: 2px;
	}
	.lchip.out {
		color: var(--ink-muted);
	}
	.lchip.stale {
		background: color-mix(in oklch, var(--color-warning) 18%, transparent);
		color: var(--ink-warning);
	}
	.lchip-x {
		display: grid;
		place-items: center;
		width: 22px;
		height: 22px;
		border: 0;
		border-radius: 999px;
		background: none;
		color: var(--ink-muted);
		cursor: pointer;
	}
	.lchip-x:hover {
		color: var(--color-error);
	}
	.lside {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.lside + .lside {
		padding-top: 10px;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 9%, transparent);
	}
	.ladd {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px;
	}
	.lchip.keeper {
		color: var(--ink-muted);
	}
	.gkrow {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 6px 12px;
	}
	.gkpick {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
	}
	.gkfixed {
		font-size: 0.78rem;
		color: var(--ink-muted);
	}
	.keeper {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 8px;
	}
	.gchip.satout {
		border-style: solid;
		border-color: color-mix(in oklch, var(--color-warning) 55%, transparent);
		color: var(--ink-warning);
		text-decoration: line-through;
	}
</style>
