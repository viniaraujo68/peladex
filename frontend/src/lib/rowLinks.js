/** @param {HTMLElement} node */
export function rowLinks(node) {
	/** @param {MouseEvent} event */
	function open(event) {
		const target = /** @type {Element} */ (event.target);
		if (target.closest('a, button, input, label')) return;
		/** @type {HTMLAnchorElement|null|undefined} */
		const link = target.closest('tr')?.querySelector('a[href]');
		link?.click();
	}
	node.addEventListener('click', open);
	return () => node.removeEventListener('click', open);
}
