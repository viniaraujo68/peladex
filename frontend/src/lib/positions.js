/** @typedef {'goalkeeper'|'defense'|'midfield'|'attack'} Line */

/** @type {Line[]} */
export const LINES = ['goalkeeper', 'defense', 'midfield', 'attack'];

export const GOALKEEPER_POSITION = 'goalkeeper';

/** @type {Line[]} */
export const FIELD_ROWS = [...LINES].reverse();

/** @param {string|null|undefined} code @returns {0|1|2} */
export function positionSide(code) {
	if (code?.startsWith('left_')) return 0;
	if (code?.startsWith('right_')) return 2;
	return 1;
}
