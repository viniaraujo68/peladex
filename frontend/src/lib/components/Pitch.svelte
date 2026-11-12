<script>
	import { Avatar } from '@viniaraujo68/plinth/components';
	import { localeTag, t } from '$lib/i18n.svelte.js';

	/**
	 * @typedef {object} PitchPlayer
	 * @property {number} id
	 * @property {string} name
	 * @property {'goalkeeper'|'defense'|'midfield'|'attack'|'bench'} line
	 * @property {string|null} position
	 * @property {string|null} [photoUrl]
	 * @property {string} [href]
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

	const outfield = $derived(
		OUTFIELD_LINES.map((line) => ({ line, players: onLine(line) })).filter(
			(band) => band.players.length > 0
		)
	);
	const goalkeepers = $derived(onLine('goalkeeper'));
	const bench = $derived(onLine('bench'));
</script>

{#snippet person(/** @type {PitchPlayer} */ player)}
	<svelte:element this={player.href ? 'a' : 'span'} href={player.href} class="player">
		<span class="ring"><Avatar name={player.name} src={player.photoUrl} size="2.25rem" /></span>
		<span class="name">{player.name}</span>
	</svelte:element>
{/snippet}

<div class="pitch" style:--team={color}>
	<div class="field">
		<span class="box" aria-hidden="true"></span>
		{#each outfield as band (band.line)}
			<div class="band">
				{#each band.players as player (player.id)}{@render person(player)}{/each}
			</div>
		{/each}
		<div class="band goal">
			{#each goalkeepers as player (player.id)}{@render person(player)}{/each}
		</div>
	</div>
	{#if bench.length}
		<div class="bench">
			<span class="bench-label">{t('pitch.bench')}</span>
			<div class="band">
				{#each bench as player (player.id)}{@render person(player)}{/each}
			</div>
		</div>
	{/if}
</div>

<style>
	.pitch {
		--team-edge: color-mix(in oklab, var(--team) 65%, var(--color-base-content));
		--marking: color-mix(in oklab, var(--team-edge) 30%, transparent);
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	.field {
		position: relative;
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		gap: 14px;
		padding: 14px 6px 10px;
		overflow: hidden;
		border: 1.5px solid var(--team-edge);
		border-radius: var(--radius-box);
		background: color-mix(in oklab, var(--team) 14%, var(--color-base-100));
	}
	.box {
		position: absolute;
		bottom: -1.5px;
		left: 50%;
		width: 52%;
		height: 72px;
		border: 1.5px solid var(--marking);
		border-bottom: 0;
		transform: translateX(-50%);
	}
	.band {
		position: relative;
		display: flex;
		flex-wrap: wrap;
		justify-content: space-evenly;
		gap: 10px 4px;
	}
	.goal {
		min-height: 58px;
	}
	.player {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 4px;
		width: 72px;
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
	.bench {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.bench .band {
		justify-content: flex-start;
	}
	.bench-label {
		font-size: 0.64rem;
		font-weight: 500;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--ink-muted);
	}
</style>
