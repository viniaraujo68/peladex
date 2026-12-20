export const FILTERS_HEIGHT = '--view-filters-height';

function panelOffset() {
	return parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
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

/** @param {string} _active */
export function revealPressedOption(_active) {
	return (/** @type {HTMLElement} */ strip) => {
		const option = strip.querySelector('[aria-pressed="true"]');
		if (!option) return;
		const bounds = strip.getBoundingClientRect();
		const box = option.getBoundingClientRect();
		if (box.left < bounds.left) strip.scrollLeft += box.left - bounds.left;
		else if (box.right > bounds.right) strip.scrollLeft += box.right - bounds.right;
	};
}

const TAB_FADE = 44;

/** @param {string} _tab */
export function revealActiveTab(_tab) {
	return (/** @type {HTMLElement} */ node) => {
		const strip = node.querySelector('[role="tablist"]');
		const tab = strip?.querySelector('[aria-selected="true"]');
		if (!strip || !tab) return;
		const bounds = strip.getBoundingClientRect();
		const box = tab.getBoundingClientRect();
		if (box.left < bounds.left) strip.scrollLeft += box.left - bounds.left;
		else if (box.right > bounds.right - TAB_FADE)
			strip.scrollLeft += box.right - bounds.right + TAB_FADE;
	};
}
