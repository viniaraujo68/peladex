/** @typedef {() => Promise<boolean>} LeaveGuard */

/** @type {Set<LeaveGuard>} */
const guards = new Set();

/** @param {LeaveGuard} guard */
export function registerLeaveGuard(guard) {
	guards.add(guard);
	return () => {
		guards.delete(guard);
	};
}

export async function confirmLeaving() {
	for (const guard of guards) {
		if (!(await guard())) return false;
	}
	return true;
}
