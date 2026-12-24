<script>
	import { sortable } from '@viniaraujo68/plinth/attachments';
	import { DragHandle } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';
	import { tidyName } from '$lib/matchdayEditor.svelte.js';
	import Icon from './Icon.svelte';
	import PlayerChipPicker from './PlayerChipPicker.svelte';
	import TeamCrest from './TeamCrest.svelte';

	/**
	 * @type {{
	 *   editor: import('$lib/matchdayEditor.svelte.js').MatchdayEditor,
	 *   query: string,
	 *   creating: boolean,
	 *   oncreate: () => unknown
	 * }}
	 */
	let { editor, query = $bindable(), creating, oncreate } = $props();
</script>

<div
	class="teamtabs"
	role="group"
	aria-label={t('day.teams')}
	{@attach sortable({ onmove: editor.moveTeam })}
>
	{#each editor.teams as team, index (team.key)}
		<div class="teamtab" class:sel={editor.activeTeam === index} data-sortable-item>
			{#if editor.teams.length > 1}
				<DragHandle class="w-6" label={t('day.moveTeam', { name: editor.teamLabel(index) })} />
			{/if}
			<button
				type="button"
				class="teamtab-pick"
				class:after-grip={editor.teams.length > 1}
				aria-pressed={editor.activeTeam === index}
				onclick={() => (editor.activeTeam = index)}
			>
				<TeamCrest name={editor.teamLabel(index)} color={team.color} />
				<span class="tname">{editor.teamLabel(index)}</span>
				<span class="tcount">{team.playerIds.length}</span>
			</button>
			{#if editor.teams.length > 2}
				<button
					type="button"
					class="teamtab-x hit-44"
					aria-label={t('day.removeTeam', { name: editor.teamLabel(index) })}
					onclick={() => editor.removeTeam(index)}
				>
					<Icon name="close" class="size-3" />
				</button>
			{/if}
		</div>
	{/each}
</div>

{#if editor.teams[editor.activeTeam]}
	<div class="block">
		<label class="blabel" for="team-name">{t('day.teamName')}</label>
		<input
			id="team-name"
			class="input w-full teamname"
			bind:value={editor.teams[editor.activeTeam].name}
			onblur={() => editor.tidyTeamName(editor.activeTeam)}
			maxlength="40"
			autocapitalize="none"
			autocomplete="off"
		/>
	</div>

	<div class="block">
		<label class="blabel" for="player-search">
			{t('day.roster')}
		</label>
		<PlayerChipPicker
			id="player-search"
			players={editor.rosterPlayers}
			exactOnly={editor.players}
			bind:query
			isOn={(id) => editor.assigned.get(id) === editor.activeTeam}
			takenBy={(id) => {
				const teamIndex = editor.assigned.get(id);
				if (teamIndex === undefined) {
					return editor.keeperIds.includes(id) ? t('day.goalkeeperTag') : null;
				}
				return teamIndex === editor.activeTeam ? null : editor.teamLabel(teamIndex);
			}}
			ontoggle={editor.togglePlayer}
			placeholder={t('day.playerSearch')}
			emptyLabel={t('day.noPlayersYet')}
			createLabel={(name) => t('day.createPlayer', { name: tidyName(name) })}
			{creating}
			{oncreate}
		>
			{#snippet after(/** @type {{ id: number, name: string }} */ player)}
				{#if editor.teams[editor.activeTeam]?.goalkeeperId === player.id}
					<span class="gkmark" title={t('day.fixedGoalkeeper', { name: player.name })}>
						<Icon name="glove" class="size-4" label={t('day.goalkeeper')} />
					</span>
				{/if}
			{/snippet}
		</PlayerChipPicker>
	</div>
{/if}

<style>
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.teamtabs {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	.teamtab {
		display: inline-flex;
		align-items: stretch;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
		background: var(--color-base-100);
	}
	.teamtab.sel {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 12%, transparent);
	}
	.teamtab:global([data-sortable-dragging]) {
		border-color: var(--color-primary);
		box-shadow: 0 6px 16px color-mix(in oklch, var(--color-base-content) 22%, transparent);
		transform: scale(1.04);
	}
	.teamtab-pick.after-grip {
		padding-left: 2px;
	}
	.teamtab-pick {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		min-height: 44px;
		padding: 0 10px;
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		font-size: 0.84rem;
		cursor: pointer;
	}
	.teamtab.sel .tname {
		font-weight: 700;
		color: var(--ink-primary);
	}
	.teamtab-x {
		display: grid;
		place-items: center;
		width: 28px;
		background: none;
		border: 0;
		border-left: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.teamtab-x:hover {
		color: var(--color-error);
	}
	.teamname {
		text-transform: lowercase;
	}
	.gkmark {
		display: inline-grid;
		place-items: center;
		min-width: 34px;
		min-height: 36px;
		border: 1px solid var(--color-primary);
		border-left: 0;
		border-radius: 0 var(--radius-field) var(--radius-field) 0;
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
		color: var(--ink-primary);
	}
</style>
