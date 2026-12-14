import { localeTag } from './i18n.svelte.js';

/**
 * @typedef {object} DraftState
 * @property {string} date
 * @property {string} venueId
 * @property {string} mvpId
 * @property {string} notes
 * @property {{ name: string, color: string, playerIds: number[] }[]} teams
 * @property {{ home: number, away: number, homeScore: number, awayScore: number,
 *   goals: { playerId: number, ownGoal: boolean, assistId: number|null }[] }[]} matches
 * @property {any} picker
 */

/** @param {number|string} groupId @param {number|null|undefined} matchdayId */
export function draftKey(groupId, matchdayId) {
	return matchdayId
		? `peladex.draft.matchday.edit.${matchdayId}`
		: `peladex.draft.matchday.${groupId}`;
}

/** @param {string} key @returns {{ savedAt: string, state: any }|null} */
function read(key) {
	try {
		const raw = localStorage.getItem(key);
		if (!raw) return null;
		const parsed = JSON.parse(raw);
		return parsed?.state ? parsed : null;
	} catch {
		return null;
	}
}

/** @param {any} state @param {string} fallbackDate @returns {DraftState} */
function normalized(state, fallbackDate) {
	return {
		date: state.date ?? fallbackDate,
		venueId: state.venueId ?? '',
		mvpId: state.mvpId ?? '',
		notes: state.notes ?? '',
		teams: (state.teams ?? []).map((/** @type {any} */ team) => ({
			name: team.name ?? '',
			color: team.color ?? '',
			playerIds: [...(team.playerIds ?? [])]
		})),
		matches: (state.matches ?? []).map((/** @type {any} */ match) => ({
			home: match.home ?? 0,
			away: match.away ?? 1,
			homeScore: match.homeScore,
			awayScore: match.awayScore,
			goals: (match.goals ?? []).map((/** @type {any} */ goal) => ({
				playerId: goal.playerId,
				ownGoal: !!goal.ownGoal,
				assistId: goal.assistId ?? null
			}))
		})),
		picker: state.picker
	};
}

/** @param {string} key */
export function createFormDraft(key) {
	let prompt = $state(read(key));
	let elsewhere = $state(false);

	/** @param {string} json */
	function write(json) {
		try {
			localStorage.setItem(
				key,
				JSON.stringify({ savedAt: new Date().toISOString(), state: JSON.parse(json) })
			);
		} catch {
			// storage blocked
		}
	}

	function clear() {
		if (elsewhere) return;
		try {
			localStorage.removeItem(key);
		} catch {
			// storage blocked
		}
	}

	return {
		get prompt() {
			return prompt;
		},
		get elsewhere() {
			return elsewhere;
		},
		/** @param {string} json */
		save(json) {
			if (!elsewhere) write(json);
		},
		clear,
		discard() {
			prompt = null;
			clear();
		},
		/** @param {string} fallbackDate @returns {DraftState|null} */
		take(fallbackDate) {
			const state = prompt?.state;
			prompt = null;
			return state ? normalized(state, fallbackDate) : null;
		},
		/** @param {StorageEvent} event */
		watch(event) {
			if (event.key !== key && event.key !== null) return;
			elsewhere = event.key !== null && event.newValue !== null;
		},
		/** @param {string} json */
		claim(json) {
			elsewhere = false;
			write(json);
		}
	};
}

/** @param {string} iso */
export function draftDate(iso) {
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return iso;
	return d.toLocaleString(localeTag(), {
		day: '2-digit',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit'
	});
}
