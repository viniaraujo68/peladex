<script>
	import { t } from '$lib/i18n.svelte.js';
	import PlayerCard from './PlayerCard.svelte';

	/**
	 * @type {{
	 *   name: string,
	 *   playersHref: string,
	 *   age?: number|null,
	 *   positions?: string[],
	 *   photoUrl?: string|null
	 * }}
	 */
	let { name, playersHref, age = null, positions = [], photoUrl = null } = $props();
</script>

<div class="title">
	<a href={playersHref} class="crumb link-hover">{t('tab.players')} ›</a>
	<PlayerCard {name} {age} {positions} {photoUrl} />
</div>

<style>
	.title {
		display: flex;
		flex-direction: column;
		gap: 8px;
		margin-bottom: 16px;
	}
	.crumb {
		align-self: flex-start;
		font-size: 0.82rem;
		color: var(--ink-muted);
	}
</style>
