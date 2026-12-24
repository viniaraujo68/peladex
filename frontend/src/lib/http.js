import {
	ApiError,
	classifyError,
	createHttpClient,
	errorMessage as rawErrorMessage,
	errorStatus
} from '@viniaraujo68/plinth/http';
import { t } from './i18n.svelte.js';

/** @type {Record<number, string>} */
const STATUS_KEYS = {
	400: 'error.invalid',
	401: 'auth.sessionEnded',
	403: 'error.forbidden',
	404: 'error.notFound',
	409: 'error.conflict',
	413: 'error.tooLarge',
	422: 'error.invalid',
	429: 'apiError.rate_limited'
};

/** @param {number} status */
export function statusMessage(status) {
	if (status >= 500) return t('error.server');
	const key = STATUS_KEYS[status];
	return key ? t(key) : t('error.http', { status });
}

/** @param {string} path */
function fieldLabel(path) {
	const name = path
		.split('.')
		.filter((part) => !/^\d+$/.test(part))
		.at(-1);
	const key = `field.${name}`;
	const label = t(key);
	return label === key ? null : label;
}

/** @param {string[]} paths */
function fieldsMessage(paths) {
	const labels = [...new Set(paths.map(fieldLabel).filter(Boolean))];
	if (!labels.length) return null;
	return t('error.invalidFields', { count: labels.length, fields: labels.join(', ') });
}

/** @param {number} status @param {any} detail */
function detailMessage(status, detail) {
	if (Array.isArray(detail)) {
		const paths = detail.map((d) => (Array.isArray(d?.loc) ? d.loc.join('.') : ''));
		return fieldsMessage(paths) ?? statusMessage(status);
	}
	const code = detail && typeof detail === 'object' ? detail.code : undefined;
	if (code === 'validation_error' && Array.isArray(detail.fields)) {
		const message = fieldsMessage(detail.fields.map(String));
		if (message) return message;
	}
	if (typeof code === 'string') {
		const key = `apiError.${code}`;
		const localized = t(key);
		if (localized !== key) return localized;
	}
	return statusMessage(status);
}

const client = createHttpClient({
	baseUrl: '/api',
	credentials: 'include',
	parseError: (status, body) => {
		const detail = body && typeof body === 'object' ? /** @type {any} */ (body).detail : undefined;
		return detailMessage(status, detail);
	}
});

let onSessionLost = () => false;

/**
 * @param {() => boolean} handler true when it took over; the failed request then never settles,
 *   since the page is leaving for the login.
 */
export function setSessionLostHandler(handler) {
	onSessionLost = handler;
}

/** @param {unknown} e */
const sessionLost = (e) =>
	e instanceof ApiError && e.status === 401 && (!e.code || e.code === 'not_authenticated');

/**
 * @template T
 * @param {() => Promise<T>} send
 * @returns {Promise<T>}
 */
async function request(send) {
	try {
		return await send();
	} catch (e) {
		if (sessionLost(e) && onSessionLost()) return new Promise(() => {});
		throw e;
	}
}

/** @param {string} p @returns {Promise<any>} */
export const get = (p) => request(() => client.get(p));
/** @param {string} p @param {any} [data] @returns {Promise<any>} */
export const post = (p, data) => request(() => client.post(p, data));
/** @param {string} p @param {any} [data] @returns {Promise<any>} */
export const put = (p, data) => request(() => client.put(p, data));
/** @param {string} p @param {any} [data] @returns {Promise<any>} */
export const patch = (p, data) => request(() => client.patch(p, data));
/** @param {string} p @returns {Promise<any>} */
export const del = (p) => request(() => client.del(p));

/** @param {unknown} e */
export function errorMessage(e) {
	return classifyError(e) === 'offline' ? t('error.network') : rawErrorMessage(e);
}

export { ApiError, errorStatus };
