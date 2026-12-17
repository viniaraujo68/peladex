<script>
	/**
	 * @typedef {'ball'|'venue'|'players'|'calendar'|'trophy'|'globe'|'lock'|'search'
	 *   |'warning'|'edit'|'restore'|'close'|'chevron'|'star'|'upload'|'plus'|'check'
	 *   |'boot'|'copy'|'info'|'trash'|'more'|'glove'} IconName
	 */

	/** @type {{ name: IconName, class?: string, label?: string }} */
	let { name, class: className = 'size-[1em]', label } = $props();

	const filled = $derived(name === 'ball' || name === 'star' || name === 'boot');
</script>

<svg
	class={className}
	viewBox="0 0 24 24"
	fill={filled ? 'currentColor' : 'none'}
	stroke={filled ? 'none' : 'currentColor'}
	stroke-width="2"
	stroke-linecap="round"
	stroke-linejoin="round"
	role={label ? 'img' : undefined}
	aria-label={label}
	aria-hidden={label ? undefined : 'true'}
>
	{#if name === 'ball'}
		<path
			d="M12 2.4A9.6 9.6 0 1 0 21.6 12 9.6 9.6 0 0 0 12 2.4Zm0 2.1 3.3 2.4-1.26 3.88h-4.08L8.7 6.9Zm-5.4 3.6 1.4 4.3-3.3 2.42A7.5 7.5 0 0 1 4.5 12a7.5 7.5 0 0 1 .3-2.1Zm10.8 0 1.8 1.8A7.5 7.5 0 0 1 19.5 12a7.5 7.5 0 0 1-.2 1.9l-3.3-2.4ZM9.96 13.9h4.08l1.3 4-1.7 1.3h-3.3l-1.7-1.3Z"
		/>
	{:else if name === 'venue'}
		<path d="M12 21.2c4.4-4.3 6.6-7.7 6.6-10.3a6.6 6.6 0 1 0-13.2 0c0 2.6 2.2 6 6.6 10.3Z" />
		<circle cx="12" cy="10.4" r="2.4" />
	{:else if name === 'players'}
		<circle cx="8.8" cy="8" r="3.2" />
		<circle cx="17.4" cy="8.8" r="2.4" />
		<path d="M2.8 19.8a6 6 0 0 1 12 0" />
		<path d="M17 19.8a5.4 5.4 0 0 1 4.2-5.3" />
	{:else if name === 'calendar'}
		<rect x="3.4" y="5.2" width="17.2" height="15.4" rx="2.6" />
		<path d="M3.4 10.2h17.2M8 2.8v3.2M16 2.8v3.2" />
	{:else if name === 'trophy'}
		<path d="M8 3.6h8v5.2a4 4 0 0 1-8 0Z" />
		<path d="M8 5.2H5.2v1.6A3.2 3.2 0 0 0 8 9.9M16 5.2h2.8v1.6a3.2 3.2 0 0 1-2.8 3.1" />
		<path d="M12 12.8v3.6M9 20.4h6M10 16.4h4l.8 4h-5.6Z" />
	{:else if name === 'globe'}
		<circle cx="12" cy="12" r="8.8" />
		<path d="M3.2 12h17.6" />
		<path d="M12 3.2c2.5 2.4 3.8 5.4 3.8 8.8s-1.3 6.4-3.8 8.8c-2.5-2.4-3.8-5.4-3.8-8.8S9.5 5.6 12 3.2Z" />
	{:else if name === 'lock'}
		<rect x="4.4" y="10.4" width="15.2" height="10.2" rx="2.6" />
		<path d="M8 10.4V7.6a4 4 0 0 1 8 0v2.8" />
	{:else if name === 'search'}
		<circle cx="10.6" cy="10.6" r="6.2" />
		<path d="m15.2 15.2 5 5" />
	{:else if name === 'warning'}
		<path d="M10.3 3.9a2 2 0 0 1 3.4 0l7.4 13a2 2 0 0 1-1.7 3H4.6a2 2 0 0 1-1.7-3l7.4-13Z" />
		<path d="M12 9.4v4.2M12 17.2h.01" />
	{:else if name === 'edit'}
		<path d="M12.5 20.5H21" />
		<path d="M16.6 3.6a2.2 2.2 0 0 1 3.1 3.1L7.4 19 3 20.2l1.2-4.4L16.6 3.6Z" />
	{:else if name === 'restore'}
		<path d="M3.2 12a8.8 8.8 0 1 0 8.8-8.8 9.5 9.5 0 0 0-6.6 2.7L3.2 8" />
		<path d="M3.2 3.2v4.9h4.9" />
	{:else if name === 'trash'}
		<path d="M4 6.6h16M9.4 6.6V4.4c0-.6.5-1 1-1h3.2c.6 0 1 .4 1 1v2.2" />
		<path d="M6.2 6.6 7 19.2c.1 1 .9 1.8 1.9 1.8h6.2c1 0 1.8-.8 1.9-1.8l.8-12.6" />
		<path d="M10 10.6v6.4M14 10.6v6.4" />
	{:else if name === 'close'}
		<path d="m6.4 6.4 11.2 11.2M17.6 6.4 6.4 17.6" />
	{:else if name === 'chevron'}
		<path d="m5.5 9.5 6.5 6 6.5-6" />
	{:else if name === 'star'}
		<path
			d="M12 2.8l2.85 5.9 6.35.92-4.6 4.5 1.1 6.42L12 17.5l-5.7 3.04 1.1-6.42-4.6-4.5 6.35-.92Z"
		/>
	{:else if name === 'upload'}
		<path d="M12 16.4V3.8M7.6 8.2 12 3.8l4.4 4.4" />
		<path d="M3.8 15.6v3a2 2 0 0 0 2 2h12.4a2 2 0 0 0 2-2v-3" />
	{:else if name === 'plus'}
		<path d="M12 5v14M5 12h14" />
	{:else if name === 'check'}
		<path d="m4.6 12.6 4.8 4.8 10-11" />
	{:else if name === 'copy'}
		<rect x="8.6" y="8.6" width="12" height="12" rx="2.4" />
		<path d="M15.4 8.6V5.8a2.4 2.4 0 0 0-2.4-2.4H5.8a2.4 2.4 0 0 0-2.4 2.4V13a2.4 2.4 0 0 0 2.4 2.4h2.8" />
	{:else if name === 'more'}
		<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3" />
	{:else if name === 'info'}
		<circle cx="12" cy="12" r="9" />
		<path d="M12 11v5.5M12 7.6h.01" />
	{:else if name === 'glove'}
		<path
			d="M7 18.5v-5.9L4.9 10.2a1.35 1.35 0 0 1 2-1.8L8.6 10V4.6a1.3 1.3 0 0 1 2.6 0v-.8a1.3 1.3 0 0 1 2.6 0v.8a1.3 1.3 0 0 1 2.6 0v1.8a1.3 1.3 0 0 1 2.6 0V13c0 2.4-.9 4.2-2 5.5Z"
		/>
		<path d="M11.2 4.6V10M13.8 4.6V10M16.4 6.4V10" />
		<rect x="6.4" y="18.5" width="11.2" height="3" rx="1" />
	{:else if name === 'boot'}
		<path
			d="M5 5.4h3.1c.8 0 1.5.6 1.66 1.4l.73 3.6c.13.66.63 1.18 1.29 1.33l5.2 1.18c2.23.5 3.82 2.48 3.82 4.77v.44H5c-.66 0-1.2-.54-1.2-1.2V6.6c0-.66.54-1.2 1.2-1.2Z"
		/>
		<rect x="3.3" y="17.9" width="17.6" height="2.1" rx="1.05" />
		<rect x="5.2" y="20" width="3" height="1.9" rx="0.95" />
		<rect x="10.5" y="20" width="3" height="1.9" rx="0.95" />
		<rect x="15.8" y="20" width="3" height="1.9" rx="0.95" />
	{/if}
</svg>
