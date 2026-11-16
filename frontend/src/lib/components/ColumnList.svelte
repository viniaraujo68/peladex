<script>
	/**
	 * @type {{
	 *   count: number,
	 *   class?: string,
	 *   children: import('svelte').Snippet
	 * }}
	 */
	let { count, class: className = '', children } = $props();

	const MAX_ROWS_PER_COLUMN = 10;

	const columns = $derived(Math.max(1, Math.ceil(count / MAX_ROWS_PER_COLUMN)));
</script>

<div class="frame {className}">
	<ol class="columns" style:--columns={columns}>
		{@render children()}
	</ol>
</div>

<style>
	.frame {
		container-type: inline-size;
		--fit: 1;
		--gap: 2rem;
	}
	@container (min-width: 62rem) {
		.columns {
			--fit: 2;
		}
	}
	@container (min-width: 94rem) {
		.columns {
			--fit: 3;
		}
	}
	.columns {
		--used: min(var(--columns), var(--fit));
		--track: calc((100cqw - (var(--fit) - 1) * var(--gap)) / var(--fit));
		width: calc(var(--used) * var(--track) + (var(--used) - 1) * var(--gap));
		column-count: var(--used);
		column-gap: var(--gap);
		font-size: 0.875rem;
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
