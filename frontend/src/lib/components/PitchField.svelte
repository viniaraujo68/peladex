<script>
	/** @type {{ color: string, children: import('svelte').Snippet }} */
	let { color, children } = $props();
</script>

<div class="field" style:--team={color}>
	<div class="markings" aria-hidden="true">
		<span class="halfway"></span>
		<span class="circle"></span>
		<span class="dot center"></span>
		{#each ['top', 'bottom'] as end (end)}
			<span class="box {end}"></span>
			<span class="small-box {end}"></span>
			<span class="dot spot {end}"></span>
			<span class="arc {end}"></span>
			<span class="goal {end}"></span>
			<span class="corner {end} left"></span>
			<span class="corner {end} right"></span>
		{/each}
	</div>
	{@render children()}
</div>

<style>
	.field {
		--team-edge: color-mix(in oklab, var(--team) 65%, var(--color-base-content));
		--marking: color-mix(in oklab, var(--team-edge) 32%, transparent);
		--turf: color-mix(in oklab, var(--team) 14%, var(--color-base-100));
		--stripe: color-mix(in oklab, var(--team) 20%, var(--color-base-100));
		--box-height: var(--pitch-box-height, 76px);
		position: relative;
		display: flex;
		flex-direction: column;
		padding: 0 6px;
		overflow: hidden;
		border: 1.5px solid var(--team-edge);
		border-radius: var(--radius-box);
		background: repeating-linear-gradient(
			to bottom,
			var(--turf) 0 34px,
			var(--stripe) 34px 68px
		);
	}
	.markings,
	.markings > span {
		position: absolute;
		pointer-events: none;
	}
	.markings {
		inset: 0;
	}
	.markings > span {
		left: 50%;
		border: 1.5px solid var(--marking);
		transform: translateX(-50%);
	}
	.halfway {
		top: 50%;
		left: 0 !important;
		width: 100%;
		border-width: 1.5px 0 0 !important;
		transform: translateY(-50%) !important;
	}
	.circle {
		top: 50%;
		width: 92px;
		height: 92px;
		border-radius: 999px;
		transform: translate(-50%, -50%) !important;
	}
	.dot {
		width: 5px;
		height: 5px;
		border: 0 !important;
		border-radius: 999px;
		background: var(--marking);
	}
	.dot.center {
		top: 50%;
		transform: translate(-50%, -50%) !important;
	}
	.box {
		width: 58%;
		height: var(--box-height);
	}
	.small-box {
		width: 28%;
		height: calc(var(--box-height) * 0.34);
	}
	.goal {
		width: 14%;
		height: 6px;
		background: color-mix(in oklab, var(--marking) 40%, transparent);
	}
	.arc {
		width: 52px;
		height: 13px;
	}
	.box.top,
	.small-box.top,
	.goal.top {
		top: -1.5px;
		border-top: 0 !important;
	}
	.box.bottom,
	.small-box.bottom,
	.goal.bottom {
		bottom: -1.5px;
		border-bottom: 0 !important;
	}
	.spot.top {
		top: calc(var(--box-height) * 0.68);
	}
	.spot.bottom {
		bottom: calc(var(--box-height) * 0.68);
	}
	.arc.top {
		top: calc(var(--box-height) - 1.5px);
		border-top: 0 !important;
		border-radius: 0 0 52px 52px;
	}
	.arc.bottom {
		bottom: calc(var(--box-height) - 1.5px);
		border-bottom: 0 !important;
		border-radius: 52px 52px 0 0;
	}
	.corner {
		width: 14px;
		height: 14px;
		border-radius: 999px;
		transform: none !important;
	}
	.corner.top {
		top: -7px;
	}
	.corner.bottom {
		bottom: -7px;
	}
	.corner.left {
		left: -7px;
	}
	.corner.right {
		left: auto;
		right: -7px;
	}
</style>
