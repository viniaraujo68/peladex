<script>
	import { Dropdown } from '@viniaraujo68/plinth/components';
	import { t } from '$lib/i18n.svelte.js';

	/**
	 * @type {{
	 *   title: string,
	 *   value: string,
	 *   active?: boolean,
	 *   expanded?: boolean,
	 *   children: import('svelte').Snippet<[string]>
	 * }}
	 */
	let { title, value, active = false, expanded = $bindable(false), children } = $props();

	const uid = $props.id();
	const titleId = `${uid}-title`;

	let menu = $state(/** @type {Dropdown|undefined} */ (undefined));

	export function close() {
		menu?.close();
	}

	/** @param {HTMLElement} node */
	function closeOnTabOut(node) {
		/** @param {KeyboardEvent} event */
		const onKeydown = (event) => {
			if (event.key !== 'Tab') return;
			setTimeout(() => {
				const panel = node.querySelector('.vf-panel');
				if (panel?.matches(':popover-open') && !panel.contains(document.activeElement)) close();
			});
		};
		node.addEventListener('keydown', onKeydown);
		return () => node.removeEventListener('keydown', onKeydown);
	}
</script>

<span class="menu" {@attach closeOnTabOut}>
	<Dropdown
		bind:this={menu}
		bind:expanded
		class="vf-trigger"
		aria-haspopup="listbox"
		data-active={active || undefined}
		aria-label={t('filters.menu', { label: title, value })}
		panelClass="vf-panel rounded-box border border-base-content/10 bg-base-100 p-2 shadow-lg"
	>
		<span class="value">{value}</span>
		<span class="caret" aria-hidden="true">▾</span>
		{#snippet content()}
			<p id={titleId} class="vf-title">{title}</p>
			{@render children(titleId)}
		{/snippet}
	</Dropdown>
</span>

<style>
	.menu {
		display: contents;
	}
	.menu :global(.vf-trigger) {
		display: inline-flex;
		flex: none;
		height: 36px;
		align-items: center;
		gap: 6px;
		padding: 0 10px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 16%, transparent);
		border-radius: var(--radius-field);
		background: var(--color-base-100);
		color: var(--color-base-content);
		font-size: 0.85rem;
		font-weight: 500;
		cursor: pointer;
	}
	.menu :global(.vf-trigger:hover) {
		border-color: color-mix(in oklch, var(--color-base-content) 32%, transparent);
	}
	.menu :global(.vf-trigger:focus-visible) {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
	.menu :global(.vf-trigger[data-active]) {
		border-color: color-mix(in oklch, var(--color-primary) 45%, transparent);
		background: color-mix(in oklch, var(--color-primary) 10%, var(--color-base-100));
		color: var(--ink-primary);
	}
	.value {
		white-space: nowrap;
	}
	.caret {
		flex: none;
		font-size: 0.7em;
		opacity: 0.6;
	}
	:global(div.vf-panel[popover]) {
		position-try: most-height top;
	}
	:global(.vf-panel [role='listbox']) {
		max-height: none;
	}
	:global(.vf-panel [role='option']) {
		min-height: 2.625rem;
	}
	:global(.vf-panel) {
		width: min(18rem, calc(100vw - 1rem));
		max-height: calc(100% - 0.5rem);
		margin-block: 0.25rem;
		overflow-y: auto;
		overscroll-behavior: contain;
	}
	.vf-title {
		padding: 2px 12px 0;
		line-height: 1.4;
		color: var(--ink-muted);
		font-size: 0.72rem;
		font-weight: 600;
		letter-spacing: 0.04em;
		text-transform: uppercase;
	}
</style>
