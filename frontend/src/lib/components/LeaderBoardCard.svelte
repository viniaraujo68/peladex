<script>
	import { t } from '$lib/i18n.svelte.js';

	/**
	 * @type {{
	 *   title: string,
	 *   hint?: string,
	 *   empty?: string|null,
	 *   onMore: () => void,
	 *   controls?: import('svelte').Snippet,
	 *   children: import('svelte').Snippet
	 * }}
	 */
	let { title, hint, empty = null, onMore, controls, children } = $props();
</script>

<section class="card board bg-base-100 p-4">
	<div class="bhead">
		<h3 class="btitle">{title}</h3>
		{@render controls?.()}
	</div>
	{#if hint}<span class="bnote">{hint}</span>{/if}
	{#if empty}
		<p class="bnote">{empty}</p>
	{:else}
		{@render children()}
	{/if}
	<button type="button" class="btn btn-sm btn-ghost more" onclick={onMore}>
		{t('leaders.seeAll')}
	</button>
</section>

<style>
	.board {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.bhead {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
	}
	.btitle {
		font-size: 0.72rem;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.bnote {
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.more {
		align-self: flex-start;
		margin-top: auto;
	}
	@media (min-width: 1000px) {
		.board {
			padding: 12px;
		}
	}
</style>
