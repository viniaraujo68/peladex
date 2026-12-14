import { dev } from '$app/environment';
import { env } from '$env/dynamic/private';
import {
	DARK_THEME,
	LIGHT_THEME,
	parseThemePreference,
	THEME_COOKIE
} from '@viniaraujo68/plinth/theme';

const SESSION_COOKIE = 'peladex_session';
const SHARE_TOKEN_PARAM = 't';

/** @type {import('@sveltejs/kit').Handle} */
export async function handle({ event, resolve }) {
	const preference = parseThemePreference(event.cookies.get(THEME_COOKIE));
	const theme =
		preference === 'light'
			? `data-theme="${LIGHT_THEME}"`
			: preference === 'dark'
				? `data-theme="${DARK_THEME}"`
				: '';
	const session = event.cookies.get(SESSION_COOKIE) ? 'data-session' : '';
	const attributes = [theme, session].filter(Boolean).join(' ');

	const response = await resolve(event, {
		transformPageChunk: ({ html }) => html.replace('%peladex.theme%', attributes)
	});
	response.headers.set('X-Content-Type-Options', 'nosniff');
	response.headers.set('X-Frame-Options', 'DENY');
	response.headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
	if (event.url.searchParams.has(SHARE_TOKEN_PARAM)) {
		response.headers.set('Cache-Control', 'private, no-store');
	}
	return response;
}

const FALLBACK_BASE = dev ? 'http://localhost:8000' : 'http://peladex-backend:8000';

function apiBase() {
	return (env.PELADEX_API_INTERNAL_URL || FALLBACK_BASE).replace(/\/+$/, '');
}

/** @type {import('@sveltejs/kit').HandleFetch} */
export async function handleFetch({ request, fetch, event }) {
	const url = new URL(request.url);
	if (url.pathname === '/api' || url.pathname.startsWith('/api/')) {
		const proxied = new Request(apiBase() + url.pathname + url.search, request);
		let clientAddress = '';
		try {
			clientAddress = event.getClientAddress();
		} catch {
			clientAddress = '';
		}
		if (clientAddress) proxied.headers.set('X-Forwarded-For', clientAddress);
		return fetch(proxied);
	}
	return fetch(request);
}
