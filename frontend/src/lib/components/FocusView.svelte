<script>
	import { MAX_ROWS_PER_COLUMN } from './ColumnList.svelte';
	import FocusBar from './FocusBar.svelte';

	/**
	 * @type {{
	 *   backLabel: string,
	 *   query: string,
	 *   onBack: () => void,
	 *   title: string,
	 *   hint?: string,
	 *   rows: number,
	 *   element?: HTMLElement,
	 *   controls?: import('svelte').Snippet,
	 *   children: import('svelte').Snippet
	 * }}
	 */
	let {
		backLabel,
		query = $bindable(),
		onBack,
		title,
		hint,
		rows,
		element = $bindable(),
		controls,
		children
	} = $props();
</script>

<div class="focus" bind:this={element}>
	<FocusBar {backLabel} bind:query {onBack} />
	{@render controls?.()}
	<section class="card bg-base-100 p-2 sm:p-4" class:narrow={rows <= MAX_ROWS_PER_COLUMN}>
		<h3 class="ftitle">{title}</h3>
		{#if hint}<span class="fnote">{hint}</span>{/if}
		{@render children()}
	</section>
</div>

<style>
	.focus {
		display: flex;
		flex-direction: column;
		gap: 14px;
	}
	.narrow {
		width: 100%;
		max-width: 36rem;
	}
	.ftitle {
		padding: 4px 8px 0;
		font-size: 0.72rem;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.fnote {
		display: block;
		padding: 2px 8px 0;
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
</style>
