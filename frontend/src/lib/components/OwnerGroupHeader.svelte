<script>
	import { t } from '$lib/i18n.svelte.js';

	/** @type {{ groupId: string, name: string, description?: string|null }} */
	let { groupId, name, description = null } = $props();
</script>

<div class="head">
	<a href="/" class="text-sm text-base-content/80 hover:text-base-content">{t('group.back')}</a>
	<h1 class="text-[2rem] font-semibold tracking-tight">{name}</h1>
	{#if description}<p class="text-base-content/80">{description}</p>{/if}
	<div class="headbtns">
		<a href={`/groups/${groupId}/matchdays/import`} class="btn">{t('group.importText')}</a>
		<a href={`/groups/${groupId}/matchdays/new`} class="btn btn-primary">
			{t('group.newMatchday')}
		</a>
	</div>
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
	.headbtns {
		display: flex;
		gap: 8px;
		margin-top: 8px;
	}
	@media (max-width: 640px) {
		.headbtns {
			align-self: stretch;
		}
		.headbtns :global(.btn) {
			flex: 1;
		}
	}
</style>
