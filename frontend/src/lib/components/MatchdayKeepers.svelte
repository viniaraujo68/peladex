<script>
	import { Select } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';
	import { tidyName } from '$lib/matchdayEditor.svelte.js';
	import { GOALKEEPER_POSITION } from '$lib/positions.js';
	import Icon from './Icon.svelte';
	import PlayerChipPicker from './PlayerChipPicker.svelte';

	/**
	 * @type {{
	 *   editor: import('$lib/matchdayEditor.svelte.js').MatchdayEditor,
	 *   query: string,
	 *   creating: boolean,
	 *   oncreate: () => unknown
	 * }}
	 */
	let { editor, query = $bindable(), creating, oncreate } = $props();

	/** @param {import('$lib/types.js').Player} player */
	const playsInGoal = (player) => player.positions.includes(GOALKEEPER_POSITION);
	const anyPlaysInGoal = $derived(editor.rosterPlayers.some(playsInGoal));
	const keeperCandidates = $derived(
		editor.showAllKeepers || query || !anyPlaysInGoal
			? editor.rosterPlayers
			: editor.rosterPlayers.filter((p) => playsInGoal(p) || editor.keeperIds.includes(p.id))
	);

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const keeperModeOptions = $derived([
		{ value: 'rotating', label: t('day.goalkeeperRotating') },
		...editor.teams.map((_, index) => ({
			value: String(index),
			label: t('day.goalkeeperFixedOf', { team: editor.teamLabel(index) })
		}))
	]);
</script>

<div class="block">
	<div class="sec-head">
		<span class="blabel">{t('day.goalkeepers')}</span>
		<button
			type="button"
			class="btn btn-ghost btn-sm"
			aria-expanded={editor.pickingKeepers}
			onclick={editor.toggleKeeperPicking}
		>
			{#if editor.pickingKeepers}
				{t('day.goalkeepersDone')}
			{:else}
				<Icon name="plus" class="size-4" />
				{t('day.addGoalkeepers')}
			{/if}
		</button>
	</div>
	{#if editor.keeperIds.length}
		<ul class="keepers">
			{#each editor.keeperIds as playerId (playerId)}
				{@const name = editor.nameById.get(playerId) ?? '?'}
				<li class="keeper">
					<span class="kname">
						<Icon name="glove" class="size-4 shrink-0 text-[var(--ink-muted)]" />
						{name}
					</span>
					<Select
						options={keeperModeOptions}
						value={editor.keeperMode(playerId)}
						aria-label={t('day.goalkeeperModeLabel', { name })}
						onchange={(mode) => editor.setKeeperMode(playerId, mode)}
						class="min-w-0 flex-[0_1_16rem]"
					/>
					<button
						type="button"
						class="kx hit-44"
						aria-label={t('day.removeGoalkeeper', { name })}
						onclick={() => editor.removeKeeper(playerId)}
					>
						<Icon name="close" class="size-3" />
					</button>
				</li>
			{/each}
		</ul>
	{/if}
	{#if editor.pickingKeepers}
		<PlayerChipPicker
			id="keeper-search"
			players={keeperCandidates}
			exactOnly={editor.players}
			bind:query
			isOn={(id) => editor.keeperIds.includes(id)}
			takenBy={(id) => {
				const teamIndex = editor.assigned.get(id);
				return teamIndex === undefined ? null : editor.teamLabel(teamIndex);
			}}
			ontoggle={editor.toggleKeeper}
			placeholder={t('day.goalkeeperSearch')}
			emptyLabel={t('day.noPlayersYet')}
			createLabel={(name) => t('day.createPlayer', { name: tidyName(name) })}
			{creating}
			{oncreate}
		/>
		{#if anyPlaysInGoal && !query}
			<button
				type="button"
				class="btn btn-ghost btn-sm self-start"
				onclick={() => (editor.showAllKeepers = !editor.showAllKeepers)}
			>
				{editor.showAllKeepers ? t('day.goalkeeperOnlyKeepers') : t('day.goalkeeperShowAll')}
			</button>
		{/if}
	{/if}
</div>

<style>
	.sec-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.keepers {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.keeper {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 8px;
	}
	.kname {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		min-width: 6rem;
		font-size: 0.86rem;
		font-weight: 600;
	}
	.kx {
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
	.kx:hover {
		color: var(--color-error);
	}
</style>
