import { goto } from '$app/navigation';
import { withNext } from '@viniaraujo68/plinth/routing';
import { confirmLeaving } from '$lib/leaveGuard.js';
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
		if (!(await confirmLeaving())) return;
		await logout();
		await goto('/');
	}
};

const SHARE_TOKEN_PARAM = 't';
const AUTH_PAGES = ['/', '/login', '/register'];

/**
 * Where the sign-in page sends the visitor back to: the current page with its query, so the same
 * tab, filter or edit form opens again. A share token never travels in it.
 * @param {URL} url
 */
export function returnPath(url) {
	if (AUTH_PAGES.includes(url.pathname)) return null;
	const params = new URLSearchParams(url.search);
	params.delete(SHARE_TOKEN_PARAM);
	return params.size ? `${url.pathname}?${params}` : url.pathname;
}

/** @param {URL} url */
export const loginUrl = (url) => withNext('/login', returnPath(url));

/** @type {Promise<void>|null} */
let loginUnderWay = null;

export const goingToLogin = () => loginUnderWay !== null;

/** @param {URL} url */
export function goToLogin(url) {
	const done = () => {
		loginUnderWay = null;
	};
	loginUnderWay ??= goto(loginUrl(url)).then(done, done);
	return loginUnderWay;
}
