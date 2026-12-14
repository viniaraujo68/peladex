import type { AsyncLocalStorage } from 'node:async_hooks';
import type { Locale } from '$lib/i18n.svelte.js';

declare global {
	var peladexRequestLocale: AsyncLocalStorage<Locale> | undefined;
}

export {};
