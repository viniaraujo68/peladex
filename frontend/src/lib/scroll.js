const PANEL_OFFSET = 80;
export const FILTERS_HEIGHT = '--view-filters-height';

function panelOffset() {
	const filters = getComputedStyle(document.documentElement).getPropertyValue(FILTERS_HEIGHT);
	return PANEL_OFFSET + (parseFloat(filters) || 0);
}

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
	if (panel.getBoundingClientRect().top < panelOffset()) panel.scrollIntoView({ block: 'start' });
}

/** @param {HTMLElement} list */
export function revealListRows(list) {
	const row = list.querySelector('li');
	if (!row || row.getBoundingClientRect().top <= window.innerHeight / 2) return;
	scrollParent(list).scrollTop += list.getBoundingClientRect().top - panelOffset();
}
