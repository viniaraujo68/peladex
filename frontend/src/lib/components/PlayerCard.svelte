<script>
	import { Avatar } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';

	/**
	 * @type {{
	 *   name: string,
	 *   age?: number|null,
	 *   positions?: string[],
	 *   photoUrl?: string|null
	 * }}
	 */
	let { name, age = null, positions = [], photoUrl = null } = $props();

	const facts = $derived([
		...(age === null ? [] : [t('player.age', { count: age })]),
		...positions.map((code) => t(`position.${code}`))
	]);
</script>

<div class="player-card">
	<Avatar {name} src={photoUrl} size="3.5rem" />
	<div class="flex min-w-0 flex-col gap-0.5">
		<h2 class="text-2xl font-semibold tracking-tight">{name}</h2>
		{#if facts.length}
			<p class="facts">{facts.join(' · ')}</p>
		{/if}
	</div>
</div>

<style>
	.player-card {
		display: flex;
		align-items: center;
		gap: 14px;
	}
	.facts {
		font-size: 0.86rem;
		color: var(--ink-muted);
	}
</style>
