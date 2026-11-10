import { goto } from '$app/navigation';
import { auth, logout } from '$lib/stores/auth.svelte.js';

/**
 * The signed-in user as plinth's chrome reads it — the top bar's avatar and account menu. Peladex
 * has no roles beyond "signed in", so every role check is open.
 * @type {import('@viniaraujo68/plinth/user').UserContext}
 */
export const user = {
	get status() {
		if (!auth.ready) return 'loading';
		return auth.user ? 'authenticated' : 'anonymous';
	},
	get data() {
		return auth.user ? { name: auth.user.username, email: '' } : null;
	},
	hasRole: () => true,
	hasAnyRole: () => true,
	hasAllRoles: () => true,
	logout: async () => {
		await logout();
		await goto('/');
	}
};
