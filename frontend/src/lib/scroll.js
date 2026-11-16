const PANEL_OFFSET = 128;

/** @param {HTMLElement} node */
export function scrollParent(node) {
	let element = node.parentElement;
	while (element) {
		const { overflowY } = getComputedStyle(element);
		const scrollable = overflowY === 'auto' || overflowY === 'scroll';
		if (scrollable && element.scrollHeight > element.clientHeight) return element;
		element = element.parentElement;
	}
	return document.scrollingElement ?? document.documentElement;
}

/** @param {HTMLElement} panel */
export function revealPanelStart(panel) {
	if (panel.getBoundingClientRect().top < PANEL_OFFSET) panel.scrollIntoView({ block: 'start' });
}

/** @param {HTMLElement} list */
export function revealListRows(list) {
	const row = list.querySelector('li');
	if (!row || row.getBoundingClientRect().top <= window.innerHeight / 2) return;
	scrollParent(list).scrollTop += list.getBoundingClientRect().top - PANEL_OFFSET;
}
