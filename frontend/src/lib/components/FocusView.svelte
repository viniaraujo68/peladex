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
	 *   aside?: import('svelte').Snippet,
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
		aside,
		children
	} = $props();

	const narrow = $derived(rows <= MAX_ROWS_PER_COLUMN);
</script>

<div class="focus" bind:this={element}>
	<FocusBar {backLabel} bind:query {onBack} />
	{@render controls?.()}
	<div class="body" class:paired={narrow && aside}>
		<section class="card bg-base-100 p-2 sm:p-4" class:narrow>
			<h3 class="ftitle">{title}</h3>
			{#if hint}<span class="fnote">{hint}</span>{/if}
			{@render children()}
		</section>
		{#if narrow && aside}<div class="aside">{@render aside()}</div>{/if}
	</div>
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
	.aside {
		display: none;
	}
	@media (min-width: 1000px) {
		.paired {
			display: grid;
			grid-template-columns: minmax(0, 36rem) minmax(0, 1fr);
			align-items: start;
			gap: 14px;
		}
		.aside {
			display: block;
			min-width: 0;
		}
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
