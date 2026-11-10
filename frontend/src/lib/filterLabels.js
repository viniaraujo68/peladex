import { t } from './i18n.svelte.js';

/** @type {Record<string, string>} */
const SYMBOLS = { gte: '≥', gt: '>', lte: '≤', lt: '<', eq: '=' };

/**
 * The words of plinth's filter bar, in the reader's language. A function so every read picks up
 * the current locale.
 *
 * @returns {import('@viniaraujo68/plinth/table').FilterLabels}
 */
export function filterLabels() {
	return {
		add: t('filter.add'),
		addGroup: t('filter.addGroup'),
		clear: t('filter.clear'),
		apply: t('filter.apply'),
		back: t('filter.back'),
		fields: t('filter.fields'),
		searchFields: t('filter.searchFields'),
		search: t('filter.search'),
		noFields: t('filter.noFields'),
		noOptions: t('filter.noOptions'),
		value: t('filter.value'),
		group: t('filter.group'),
		combinator: (combinator) => t(`filter.${combinator}`),
		toggleCombinator: (next) => t(next === 'and' ? 'filter.matchAll' : 'filter.matchAny'),
		operator: (operator, column) => {
			if (operator === 'contains') return t('filter.contains');
			if (operator === 'in' || (operator === 'eq' && column.filter?.kind === 'text')) {
				return t('filter.is');
			}
			return SYMBOLS[operator];
		},
		operatorGroup: (column) => t('filter.comparison', { column: column.label }),
		remove: (description) => t('filter.remove', { filter: description }),
		removeGroup: t('filter.removeGroup'),
		edit: (description) => t('filter.edit', { filter: description })
	};
}
