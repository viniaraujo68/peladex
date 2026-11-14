<script>
	import { Avatar } from '@viniaraujo68/plinth/components';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import Icon from './Icon.svelte';
	import PitchField from './PitchField.svelte';

	/**
	 * @typedef {object} PitchPlayer
	 * @property {number} id
	 * @property {string} name
	 * @property {'goalkeeper'|'defense'|'midfield'|'attack'|'bench'} line
	 * @property {string|null} position
	 * @property {string|null} [photoUrl]
	 * @property {string} [href]
	 * @property {number} [goals]
	 * @property {number} [assists]
	 */

	/** @type {{ players: PitchPlayer[], color: string }} */
	let { players, color } = $props();

	const OUTFIELD_LINES = ['attack', 'midfield', 'defense'];

	/** @param {string|null} position */
	const side = (position) =>
		position?.startsWith('left_') ? 0 : position?.startsWith('right_') ? 2 : 1;

	/** @param {string} line */
	const onLine = (line) =>
		players
			.filter((player) => player.line === line)
			.sort(
				(a, b) =>
					side(a.position) - side(b.position) || a.name.localeCompare(b.name, localeTag())
			);

	/** @param {PitchPlayer[]} band */
	const withOpenSides = (band) => {
		const sides = new Set(band.map((player) => side(player.position)));
		if (!sides.has(0) && !sides.has(2)) return band;
		return [...(sides.has(0) ? [] : [null]), ...band, ...(sides.has(2) ? [] : [null])];
	};

	const outfield = $derived(
		OUTFIELD_LINES.map((line) => ({ line, slots: withOpenSides(onLine(line)) })).filter(
			(band) => band.slots.length > 0
		)
	);
	const goalkeepers = $derived(onLine('goalkeeper'));
	const bench = $derived(onLine('bench'));
</script>

{#snippet person(/** @type {PitchPlayer} */ player)}
	<svelte:element this={player.href ? 'a' : 'span'} href={player.href} class="player">
		<span class="ring"><Avatar name={player.name} src={player.photoUrl} size="var(--avatar)" /></span>
		<span class="name">{player.name}</span>
		{#if player.goals || player.assists}
			<span class="tally">
				{#if player.goals}
					<span class="count">
						<Icon name="ball" label={t('records.totalGoals')} />({player.goals})
					</span>
				{/if}
				{#if player.assists}
					<span class="count">
						<Icon name="boot" label={t('day.assist')} />({player.assists})
					</span>
				{/if}
			</span>
		{/if}
	</svelte:element>
{/snippet}

<div class="pitch" style:--team={color}>
	<div class="main">
		<PitchField {color}>
			<div class="lines">
				{#each outfield as band (band.line)}
					<div class="band {band.line}">
						{#each band.slots as player, index (player?.id ?? `open-${index}`)}
							{#if player}{@render person(player)}{:else}<span class="player" aria-hidden="true"></span>{/if}
						{/each}
					</div>
				{/each}
				<div class="band goalkeeper">
					{#each goalkeepers as player (player.id)}{@render person(player)}{/each}
				</div>
			</div>
		</PitchField>
	</div>
	{#if bench.length}
		<div class="bench">
			<span class="label">{t('pitch.bench')}</span>
			{#each bench as player (player.id)}{@render person(player)}{/each}
		</div>
	{/if}
</div>

<style>
	.pitch {
		--team-edge: color-mix(in oklab, var(--team) 65%, var(--color-base-content));
		--avatar: 2.25rem;
		flex: 1;
		display: flex;
		align-items: stretch;
		gap: 6px;
	}
	.main {
		flex: 1;
		min-width: 0;
		display: flex;
		flex-direction: column;
	}
	.label {
		font-size: 0.58rem;
		font-weight: 600;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--ink-muted);
	}
	.band {
		position: relative;
		display: flex;
		flex-wrap: wrap;
		justify-content: space-evenly;
		gap: 10px 4px;
	}
	.lines {
		position: relative;
		flex: 1;
		display: grid;
		grid-template-rows: 76px 1fr 0 1fr 76px;
		min-height: 440px;
	}
	.attack {
		grid-row: 2;
		margin-bottom: 30px;
	}
	.midfield {
		position: absolute;
		top: 50%;
		left: 0;
		right: 0;
		transform: translateY(calc(var(--avatar) / -2));
	}
	.defense {
		grid-row: 4;
		margin-top: 64px;
	}
	.attack,
	.defense {
		align-self: center;
	}
	.goalkeeper {
		grid-row: 5;
		align-self: end;
		padding-bottom: 8px;
	}
	.player {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 3px;
		width: clamp(56px, 30%, 70px);
	}
	.ring {
		display: flex;
		border-radius: 999px;
		box-shadow:
			0 0 0 2px var(--color-base-100),
			0 0 0 4px var(--team-edge);
	}
	.name {
		max-width: 100%;
		margin-top: 1px;
		font-size: 0.72rem;
		font-weight: 600;
		line-height: 1.15;
		text-align: center;
		overflow-wrap: break-word;
	}
	a.player:hover .name {
		color: var(--ink-primary);
		text-decoration: underline;
	}
	.tally {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 0 5px;
		font-size: 0.66rem;
		font-weight: 600;
		font-variant-numeric: tabular-nums;
		color: color-mix(in oklab, var(--color-base-content) 80%, transparent);
	}
	.count {
		display: inline-flex;
		align-items: center;
		gap: 1px;
		white-space: nowrap;
	}
	.bench {
		--avatar: 1.6rem;
		flex: none;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 10px;
		width: 54px;
		padding: 8px 0;
		border-radius: var(--radius-box);
		background: color-mix(in oklab, var(--team) 7%, var(--color-base-100));
	}
	.bench .player {
		width: 54px;
	}
	.bench .ring {
		box-shadow:
			0 0 0 1.5px var(--color-base-100),
			0 0 0 3px var(--team-edge);
	}
	.bench .name {
		font-size: 0.62rem;
	}
</style>
