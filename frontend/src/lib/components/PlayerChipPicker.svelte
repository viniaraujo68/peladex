<script>
	import { fold } from '$lib/fold.js';
	import { t } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';

	/** @typedef {{ id: number, name: string }} Candidate */

	/**
	 * @type {{
	 *   id: string,
	 *   players: Candidate[],
	 *   isOn: (id: number) => boolean,
	 *   ontoggle: (id: number) => void,
	 *   placeholder: string,
	 *   query?: string,
	 *   exactOnly?: Candidate[],
	 *   takenBy?: (id: number) => string|null,
	 *   emptyLabel?: string,
	 *   createLabel?: (name: string) => string,
	 *   creating?: boolean,
	 *   oncreate?: (name: string) => void,
	 *   after?: import('svelte').Snippet<[Candidate]>
	 * }}
	 */
	let {
		id,
		players,
		isOn,
		ontoggle,
		placeholder,
		query = $bindable(''),
		exactOnly = [],
		takenBy = () => null,
		emptyLabel,
		createLabel,
		creating = false,
		oncreate,
		after
	} = $props();

	const foldedQuery = $derived(fold(query));
	const exact = $derived(
		foldedQuery
			? ([...players, ...exactOnly].find((p) => fold(p.name) === foldedQuery) ?? null)
			: null
	);
	const shown = $derived.by(() => {
		if (!foldedQuery) return players;
		const found = players.filter((p) => fold(p.name).includes(foldedQuery));
		return exact && !found.includes(exact) ? [exact, ...found] : found;
	});
	const target = $derived.by(() => {
		if (!foldedQuery) return null;
		if (exact) return exact;
		return (
			shown.find((p) => !isOn(p.id) && takenBy(p.id) === null) ??
			shown.find((p) => isOn(p.id)) ??
			null
		);
	});
	const canCreate = $derived(!!oncreate && !!foldedQuery && !exact);
	const enterCreates = $derived(canCreate && shown.length === 0);

	/** @param {number} playerId */
	function pick(playerId) {
		ontoggle(playerId);
		query = '';
	}

	/** @param {KeyboardEvent} ev */
	function onkeydown(ev) {
		if (ev.key === 'Escape' && query) {
			ev.preventDefault();
			query = '';
			return;
		}
		if (ev.key !== 'Enter') return;
		ev.preventDefault();
		if (target) pick(target.id);
		else if (enterCreates) oncreate?.(query.trim());
	}
</script>

<label class="input w-full">
	<Icon name="search" class="size-4 opacity-60" />
	<input
		{id}
		type="search"
		class="grow"
		{placeholder}
		bind:value={query}
		{onkeydown}
		autocapitalize="none"
		autocomplete="off"
		enterkeyhint="done"
	/>
</label>
{#if target}
	<p class="tiphint">
		{t(isOn(target.id) ? 'picker.enterUnmarks' : 'picker.enterMarks', { name: target.name })}
	</p>
{:else if enterCreates}
	<p class="tiphint">{t('day.enterCreates')}</p>
{/if}
{#if players.length === 0 && !foldedQuery && emptyLabel}
	<p class="hint">{emptyLabel}</p>
{:else if shown.length}
	<div class="roster">
		{#each shown as player (player.id)}
			{@const taken = takenBy(player.id)}
			<span class="pchip-wrap">
				<button
					type="button"
					class="pchip"
					class:on={isOn(player.id)}
					class:taken={taken !== null}
					class:target={target?.id === player.id}
					aria-pressed={isOn(player.id)}
					onclick={() => pick(player.id)}
				>
					{player.name}
					{#if taken !== null}<span class="ptag">{taken}</span>{/if}
				</button>
				{@render after?.(player)}
			</span>
		{/each}
	</div>
{:else}
	<p class="hint">{t('day.playerNoMatch')}</p>
{/if}
{#if canCreate && createLabel}
	<button
		type="button"
		class="btn btn-sm btn-soft self-start"
		disabled={creating}
		onclick={() => oncreate?.(query.trim())}
	>
		<Icon name="plus" class="size-4" />
		{createLabel(query)}
	</button>
{/if}

<style>
	.roster {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}
	.pchip-wrap {
		display: inline-flex;
	}
	.pchip {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		min-height: 36px;
		padding: 5px 11px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		background: var(--color-base-100);
		color: var(--color-base-content);
		font-size: 0.82rem;
		cursor: pointer;
	}
	.pchip-wrap .pchip:not(:last-child) {
		border-top-right-radius: 0;
		border-bottom-right-radius: 0;
	}
	.pchip.on {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 16%, transparent);
		color: var(--ink-primary);
		font-weight: 600;
	}
	.pchip.taken {
		opacity: 0.6;
	}
	.pchip.target {
		outline: 2px solid var(--color-primary);
		outline-offset: 1px;
		opacity: 1;
	}
	.ptag {
		font-size: 0.64rem;
		text-transform: uppercase;
		letter-spacing: 0.04em;
		color: var(--ink-muted);
	}
	.tiphint {
		font-size: 0.7rem;
		color: var(--ink-muted);
	}
	.hint {
		font-size: 0.76rem;
		color: var(--ink-muted);
	}
</style>
