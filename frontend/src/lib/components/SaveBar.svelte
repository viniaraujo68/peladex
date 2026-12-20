<script>
	/**
	 * @type {{
	 *   label?: string,
	 *   status: import('svelte').Snippet,
	 *   children: import('svelte').Snippet
	 * }}
	 */
	let { label, status, children } = $props();
</script>

<div class="savebar" role={label ? 'region' : undefined} aria-label={label}>
	<div class="savestatus">{@render status()}</div>
	<div class="saveactions">{@render children()}</div>
</div>

<style>
	.savebar {
		position: sticky;
		bottom: 0;
		z-index: 20;
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		margin-inline: calc(-1 * var(--page-gutter));
		padding: 12px var(--page-gutter) calc(12px + env(safe-area-inset-bottom));
		background: color-mix(in oklch, var(--color-base-100) 92%, transparent);
		backdrop-filter: blur(10px);
		border-top: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
	}
	.savestatus {
		font-size: 0.8rem;
		min-width: 0;
		flex: 1 1 140px;
	}
	.saveactions {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.saveactions :global(.btn) {
		white-space: nowrap;
	}
	@media (max-width: 560px) {
		.savebar {
			gap: 6px;
			padding-top: 8px;
		}
		.saveactions {
			flex: 1 1 100%;
		}
		.saveactions :global(.btn) {
			flex: 1;
			min-height: 44px;
		}
	}
</style>
