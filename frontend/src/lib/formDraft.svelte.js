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
function remove(key) {
	try {
		localStorage.removeItem(key);
	} catch {
		// storage blocked
	}
}

/** @param {string} key */
export function createFormDraft(key) {
	const pendingKey = `${key}.pending`;
	let prompt = $state(read(key));
	let pending = prompt ? read(pendingKey) : null;
	let elsewhere = $state(false);
	if (!prompt) {
		prompt = read(pendingKey);
		if (prompt) {
			write(prompt.state, key);
			remove(pendingKey);
		}
	}

	/** @param {any} state @param {string} target */
	function write(state, target) {
		try {
			localStorage.setItem(
				target,
				JSON.stringify({ savedAt: new Date().toISOString(), state })
			);
		} catch {
			// storage blocked
		}
	}

	function clear() {
		if (elsewhere) return;
		remove(key);
		remove(pendingKey);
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
			if (!elsewhere) write(JSON.parse(json), prompt ? pendingKey : key);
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
			remove(pendingKey);
			return state ? normalized(state, fallbackDate) : null;
		},
		/** @param {string} fallbackDate @returns {DraftState|null} */
		takePending(fallbackDate) {
			const state = pending?.state;
			pending = null;
			return state ? normalized(state, fallbackDate) : null;
		},
		/** @param {StorageEvent} event */
		watch(event) {
			if (event.key !== key && event.key !== pendingKey && event.key !== null) return;
			elsewhere = event.key !== null && event.newValue !== null;
		},
		/** @param {string} json */
		claim(json) {
			elsewhere = false;
			write(JSON.parse(json), prompt ? pendingKey : key);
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
