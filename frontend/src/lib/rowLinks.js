const MIDDLE_BUTTON = 1;

/** @param {HTMLElement} node */
export function rowLinks(node) {
	/** @param {MouseEvent} event */
	function open(event) {
		const target = /** @type {Element} */ (event.target);
		if (target.closest('a, button, input, label')) return;
		if (event.type === 'auxclick' && event.button !== MIDDLE_BUTTON) return;
		if (event.altKey || window.getSelection()?.toString()) return;
		/** @type {HTMLAnchorElement|null|undefined} */
		const link = target.closest('tr')?.querySelector('a[href]');
		if (!link) return;
		if (event.button === MIDDLE_BUTTON || event.ctrlKey || event.metaKey || event.shiftKey) {
			window.open(link.href, '_blank', 'noopener');
		} else {
			link.click();
		}
	}
	node.addEventListener('click', open);
	node.addEventListener('auxclick', open);
	return () => {
		node.removeEventListener('click', open);
		node.removeEventListener('auxclick', open);
	};
}

/** @param {() => void} activate */
export function rowTap(activate) {
	return (/** @type {HTMLElement} */ node) => {
		/** @param {MouseEvent} event */
		function onClick(event) {
			if (/** @type {Element} */ (event.target).closest('a, button, input, label')) return;
			if (window.getSelection()?.toString()) return;
			activate();
		}
		node.addEventListener('click', onClick);
		return () => node.removeEventListener('click', onClick);
	};
}
