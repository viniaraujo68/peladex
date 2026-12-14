import { createI18n } from '@viniaraujo68/plinth/i18n';
import pt from './i18n/pt.js';
import en from './i18n/en.js';
import { fold } from './fold.js';

/** @typedef {'pt'|'en'} Locale */

/** @type {Record<Locale, import('@viniaraujo68/plinth/i18n').Dictionary>} */
const dicts = { pt, en };

/** @type {Record<Locale, string>} */
export const LOCALE_TAGS = { pt: 'pt-BR', en: 'en-US' };

export const i18n = createI18n({
	dictionaries: dicts,
	tags: LOCALE_TAGS,
	fallback: 'pt',
	unmatched: 'en',
	storageKey: 'peladex.locale',
	cookie: true,
	serverLocale: () => globalThis.peladexRequestLocale?.getStore()
});

export const { t, setLocale } = i18n;

export function localeTag() {
	return i18n.tag;
}

const TEAM_COLOR_WORDS = new Map(
	Object.values(dicts).flatMap((dict) =>
		Object.entries(dict)
			.filter(([key, value]) => key.startsWith('teamColor.') && typeof value === 'string')
			.map(([key, value]) => [fold(/** @type {string} */ (value)), key])
	)
);

/**
 * @param {string} name
 * @returns {string}
 */
export function teamName(name) {
	const key = TEAM_COLOR_WORDS.get(fold(name ?? ''));
	return key ? t(key) : name;
}
