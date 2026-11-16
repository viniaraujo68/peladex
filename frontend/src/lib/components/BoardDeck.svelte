<script>
	/**
	 * @type {{
	 *   count: number,
	 *   label: string,
	 *   head?: import('svelte').Snippet,
	 *   children: import('svelte').Snippet
	 * }}
	 */
	let { count, label, head, children } = $props();

	const MAX_COLUMNS = 5;
	const MAX_WIDE_COLUMNS = 7;
	const MAX_WIDEST_COLUMNS = 8;

	let current = $state(0);

	/** @param {number} max */
	const balanced = (max) => Math.ceil(count / Math.ceil(count / max));
	const columns = $derived(balanced(MAX_COLUMNS));
	const wideColumns = $derived(balanced(MAX_WIDE_COLUMNS));
	const widestColumns = $derived(balanced(MAX_WIDEST_COLUMNS));

	/** @param {Event & { currentTarget: HTMLElement }} event */
	function track(event) {
		const deck = event.currentTarget;
		const items = /** @type {HTMLElement[]} */ ([...deck.children]);
		if (deck.scrollLeft >= deck.scrollWidth - deck.clientWidth - 2) {
			current = items.length - 1;
			return;
		}
		let nearest = 0;
		items.forEach((item, index) => {
			const distance = Math.abs(item.offsetLeft - deck.scrollLeft);
			if (distance < Math.abs(items[nearest].offsetLeft - deck.scrollLeft)) nearest = index;
		});
		current = nearest;
	}
</script>

<div class="wrap">
	{#if head || count > 1}
		<div class="head" class:bare={!head}>
			{@render head?.()}
			{#if count > 1}<span class="tcount">{current + 1}/{count}</span>{/if}
		</div>
	{/if}
	<div
		class="deck"
		style:--columns={columns}
		style:--wide-columns={wideColumns}
		style:--widest-columns={widestColumns}
		role="region"
		aria-label={label}
		onscroll={track}
	>
		{@render children()}
	</div>
</div>

<style>
	.wrap {
		display: flex;
		flex-direction: column;
		gap: 10px;
	}
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
	}
	.tcount {
		display: none;
		margin-left: auto;
		padding: 0.15em 0.6em;
		border-radius: 999px;
		background: color-mix(in oklch, var(--color-base-content) 10%, transparent);
		font-size: 0.72rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
	}
	.deck {
		position: relative;
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
		gap: 12px;
	}
	@media (min-width: 1000px) {
		.deck {
			grid-template-columns: repeat(var(--columns), minmax(0, 1fr));
		}
	}
	@media (min-width: 1500px) {
		.deck {
			grid-template-columns: repeat(var(--wide-columns), minmax(0, 1fr));
		}
	}
	@media (min-width: 1640px) {
		.deck {
			grid-template-columns: repeat(var(--widest-columns), minmax(0, 1fr));
		}
	}
	.head.bare {
		display: none;
	}
	@media (max-width: 640px) {
		.head.bare {
			display: flex;
		}
		.tcount {
			display: inline-block;
		}
		.deck {
			display: flex;
			overflow-x: auto;
			overscroll-behavior-x: contain;
			scroll-snap-type: x mandatory;
			scrollbar-width: none;
		}
		.deck::-webkit-scrollbar {
			display: none;
		}
		.deck > :global(*) {
			flex: 0 0 86%;
			scroll-snap-align: start;
		}
	}
</style>
