<script>
	/**
	 * @type {{
	 *   count: number,
	 *   class?: string,
	 *   children: import('svelte').Snippet
	 * }}
	 */
	let { count, class: className = '', children } = $props();

	const MIN_ROWS_PER_COLUMN = 10;

	const columns = $derived(Math.max(1, Math.ceil(count / MIN_ROWS_PER_COLUMN)));
</script>

<ol class="columns {className}" style:column-count={columns}>
	{@render children()}
</ol>

<style>
	.columns {
		column-width: 30rem;
		column-gap: 32px;
		clip-path: inset(1px 0 0);
	}
	.columns > :global(li) {
		break-inside: avoid;
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 7%, transparent);
		border-bottom: 0;
	}
	.columns > :global(li:first-child) {
		border-top: 0;
	}
</style>
