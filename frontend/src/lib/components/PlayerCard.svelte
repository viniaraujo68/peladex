<script>
	import { Avatar } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';

	/**
	 * @type {{
	 *   name: string,
	 *   age?: number|null,
	 *   positions?: string[],
	 *   photoUrl?: string|null,
	 *   titled?: boolean
	 * }}
	 */
	let { name, age = null, positions = [], photoUrl = null, titled = true } = $props();

</script>

<div class="player-card">
	<Avatar {name} src={photoUrl} size="3.5rem" />
	<div class="flex min-w-0 flex-col gap-0.5">
		{#if titled}<h1 class="text-2xl font-semibold tracking-tight">{name}</h1>{/if}
		{#if age !== null}
			<p class="age">{t('player.age', { count: age })}</p>
		{/if}
		{#if positions.length}
			<div class="positions">
				{#each positions as code (code)}
					<span class="badge badge-soft badge-sm">{t(`position.${code}`)}</span>
				{/each}
			</div>
		{/if}
	</div>
</div>

<style>
	.player-card {
		display: flex;
		align-items: center;
		gap: 14px;
	}
	.age {
		font-size: 0.86rem;
		color: var(--ink-muted);
	}
	.positions {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin-top: 4px;
	}
</style>
