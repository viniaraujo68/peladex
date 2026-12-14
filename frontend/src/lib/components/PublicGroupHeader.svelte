<script>
	import { t } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';

	/** @type {{ name: string, description?: string|null, publicPage?: boolean }} */
	let { name, description = null, publicPage = true } = $props();
</script>

<div class="head">
	{#if publicPage}
		<span class="badge badge-soft badge-primary pbadge">
			<Icon name="ball" />
			{t('public.badge')}
		</span>
	{/if}
	<h1 class="text-2xl font-semibold tracking-tight sm:text-[2rem]">{name}</h1>
	{#if description}<p class="text-sm text-base-content/80 sm:text-base">{description}</p>{/if}
</div>

<style>
	.head {
		display: flex;
		flex-direction: column;
		gap: 8px;
		align-items: center;
		text-align: center;
		margin-bottom: 24px;
	}
	@media (max-width: 640px) {
		.head {
			gap: 2px;
			margin-bottom: 12px;
		}
		.pbadge {
			display: none;
		}
	}
</style>
