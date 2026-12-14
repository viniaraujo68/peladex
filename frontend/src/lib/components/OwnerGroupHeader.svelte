<script>
	import { t } from '$lib/i18n.svelte.js';

	/** @type {{ groupId: string, name: string, description?: string|null }} */
	let { groupId, name, description = null } = $props();
</script>

<div class="head">
	<a href="/" class="back text-sm text-base-content/80 hover:text-base-content">
		<span aria-hidden="true">←</span>
		<span class="back-label">{t('home.myGroups')}</span>
	</a>
	<div class="titles">
		<h1 class="title font-semibold tracking-tight">{name}</h1>
		{#if description}<p class="desc text-base-content/80" title={description}>{description}</p>{/if}
	</div>
	<div class="headbtns">
		<a href={`/groups/${groupId}/matchdays/import`} class="btn">{t('group.importText')}</a>
		<a href={`/groups/${groupId}/matchdays/new`} class="btn btn-primary">
			{t('group.newMatchday')}
		</a>
	</div>
</div>

<style>
	.head {
		display: grid;
		grid-template-columns: minmax(max-content, 1fr) minmax(0, auto) minmax(max-content, 1fr);
		grid-template-areas: 'back titles actions';
		align-items: center;
		gap: 4px 16px;
		margin-bottom: 20px;
	}
	.back {
		grid-area: back;
		justify-self: start;
	}
	.titles {
		grid-area: titles;
		min-width: 0;
		text-align: center;
	}
	.headbtns {
		grid-area: actions;
		justify-self: end;
		display: flex;
		gap: 8px;
	}
	.title {
		font-size: 2rem;
		line-height: 1.15;
		overflow-wrap: anywhere;
	}
	.desc {
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
		overflow-wrap: anywhere;
	}
	@media (max-width: 900px) {
		.head {
			grid-template-columns: minmax(0, 1fr);
			grid-template-areas: 'back' 'titles' 'actions';
			justify-items: center;
		}
		.back {
			justify-self: center;
		}
		.headbtns {
			justify-self: stretch;
			justify-content: center;
			margin-top: 6px;
		}
		.title {
			font-size: 1.6rem;
		}
	}
	@media (max-width: 640px) {
		.head {
			grid-template-columns: auto minmax(0, 1fr);
			grid-template-areas: 'back titles' 'actions actions';
			justify-items: stretch;
			column-gap: 4px;
			margin-bottom: 12px;
		}
		.back {
			display: grid;
			place-items: center;
			align-self: start;
			width: 44px;
			height: 44px;
			margin-left: -12px;
			font-size: 1.25rem;
		}
		.back-label {
			position: absolute;
			width: 1px;
			height: 1px;
			overflow: hidden;
			clip-path: inset(50%);
			white-space: nowrap;
		}
		.titles {
			text-align: left;
		}
		.title {
			font-size: 1.45rem;
		}
		.headbtns :global(.btn) {
			flex: 1;
			min-height: 44px;
			height: auto;
		}
		.desc {
			font-size: 0.9rem;
		}
	}
</style>
