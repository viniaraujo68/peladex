<script>
	import { onMount, tick } from 'svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { Avatar, SegmentedControl, Select } from '@viniaraujo68/plinth/components';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { page } from '$app/state';
	import { del, get, patch, post, errorMessage } from '$lib/http.js';
	import { registerLeaveGuard } from '$lib/leaveGuard.js';
	import { auth } from '$lib/stores/auth.svelte.js';
	import { localeTag, t } from '$lib/i18n.svelte.js';
	import { groupShareLink } from '$lib/share.js';
	import { ownerPhotoUrl } from '$lib/photo.js';
	import { trackingLevelOptions } from '$lib/tracking.svelte.js';
	import Icon from './Icon.svelte';
	import PlayerProfileModal from './PlayerProfileModal.svelte';
	import SaveBar from './SaveBar.svelte';

	/**
	 * @type {{
	 *   group: import('$lib/types.js').Group,
	 *   players: import('$lib/types.js').Player[],
	 *   venues: import('$lib/types.js').Named[],
	 *   positions: import('$lib/types.js').Position[],
	 *   onchange: (updated?: import('$lib/types.js').Group) => void
	 * }}
	 */
	let {
		group,
		players = $bindable(),
		venues = $bindable(),
		positions,
		onchange
	} = $props();

	const POINTS_MAX = 10;
	const OUTFIELD_MAX = 10;
	/** @type {import('$lib/types.js').Group['visibility'][]} */
	const VISIBILITIES = ['public', 'private'];
	/** @type {import('$lib/types.js').Group['standings_order'][]} */
	const STANDINGS_ORDERS = ['points', 'win_rate'];

	/** @param {import('$lib/types.js').Group} g */
	const formOf = (g) => ({
		name: g.name,
		description: g.description,
		visibility: g.visibility,
		win_points: g.win_points,
		draw_points: g.draw_points,
		loss_points: g.loss_points,
		default_tracking_level: g.default_tracking_level,
		standings_order: g.standings_order,
		outfield_players: g.outfield_players,
		default_venue_id: String(g.default_venue_id ?? '')
	});

	// svelte-ignore state_referenced_locally
	let form = $state(formOf(group));
	let saving = $state(false);
	let error = $state('');

	let newPlayer = $state('');
	let editingId = $state(/** @type {number|null} */ (null));
	let editingName = $state('');
	let newVenue = $state('');
	let leaving = false;
	let profileModal = $state(/** @type {PlayerProfileModal|undefined} */ (undefined));

	const shareUrl = $derived(groupShareLink(page.url.origin, group));

	const dirty = $derived(JSON.stringify(form) !== JSON.stringify(formOf(group)));

	/** @param {unknown} value @param {number} min @param {number} max */
	const inRange = (value, min, max) =>
		typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max;

	/** @param {typeof form} f */
	function pointsError(f) {
		const { win_points: win, draw_points: draw, loss_points: loss } = f;
		if (![win, draw, loss].every((value) => inRange(value, 0, POINTS_MAX))) {
			return t('settings.numberRange', { min: 0, max: POINTS_MAX });
		}
		return win > loss && win >= draw && draw >= loss ? '' : t('settings.pointsOrder');
	}

	const fieldErrors = $derived({
		name: form.name.trim() ? '' : t('settings.nameRequired'),
		points: pointsError(form),
		outfield: inRange(form.outfield_players, 1, OUTFIELD_MAX)
			? ''
			: t('settings.numberRange', { min: 1, max: OUTFIELD_MAX })
	});
	const invalid = $derived(Object.values(fieldErrors).some(Boolean));

	/** @type {import('@viniaraujo68/plinth/components').SelectOption[]} */
	const venueOptions = $derived(venues.map((v) => ({ value: String(v.id), label: v.name })));

	async function confirmDiscard() {
		if (!dirty || leaving) return true;
		const confirmed = await confirm({
			title: t('settings.unsavedTitle'),
			description: t('settings.unsavedBody'),
			confirmLabel: t('settings.discardChanges'),
			danger: true
		});
		leaving = confirmed;
		return confirmed;
	}

	onMount(() => registerLeaveGuard(confirmDiscard));

	beforeNavigate((navigation) => {
		if (!dirty || leaving || auth.sessionEnded) return;
		navigation.cancel();
		if (navigation.willUnload) return;
		const target = navigation.to?.url;
		confirmDiscard().then((confirmed) => {
			if (confirmed && target) goto(target);
		});
	});

	/**
	 * @template {string} T
	 * @param {KeyboardEvent} e
	 * @param {T[]} values
	 * @param {T} current
	 * @param {(value: T) => void} set
	 * @param {string} idPrefix
	 */
	function radioKeys(e, values, current, set, idPrefix) {
		const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
		if (!step) return;
		e.preventDefault();
		const next = values[(values.indexOf(current) + step + values.length) % values.length];
		set(next);
		tick().then(() => document.getElementById(`${idPrefix}-${next}`)?.focus());
	}

	function discard() {
		form = formOf(group);
		error = '';
	}

	async function save() {
		if (invalid) return;
		saving = true;
		error = '';
		try {
			const updated = await patch(`/groups/${group.id}`, {
				...form,
				name: form.name.trim(),
				default_venue_id: form.default_venue_id ? Number(form.default_venue_id) : null
			});
			form = formOf(updated);
			toast.success(t('toast.settingsSaved'));
			onchange(updated);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			saving = false;
		}
	}

	async function addPlayer() {
		const value = newPlayer.trim();
		if (!value) return;
		try {
			const created = await post(`/groups/${group.id}/players`, { name: value });
			players = [...players, created].sort((a, b) => a.name.localeCompare(b.name, localeTag()));
			newPlayer = '';
			toast.success(t('toast.playerAdded', { name: created.name }));
			onchange();
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	/** @param {import('$lib/types.js').Player} player */
	async function removePlayer(player) {
		const confirmed = await confirm({
			title: t('settings.removePlayerTitle', { name: player.name }),
			description: t('settings.removePlayerBody'),
			confirmLabel: t('common.remove'),
			danger: true
		});
		if (!confirmed) return false;
		try {
			await del(`/groups/${group.id}/players/${player.id}`);
			players = await get(`/groups/${group.id}/players`);
		} catch (e) {
			toast.error(errorMessage(e));
			return false;
		}
		const kept = players.some((p) => p.id === player.id);
		toast.success(t(kept ? 'toast.playerDeactivated' : 'toast.playerDeleted', { name: player.name }));
		onchange();
		return true;
	}

	/** @param {import('$lib/types.js').Player} player */
	function startRename(player) {
		editingId = player.id;
		editingName = player.name;
	}

	function cancelRename() {
		editingId = null;
		editingName = '';
	}

	/** @param {import('$lib/types.js').Player} player */
	async function renamePlayer(player) {
		if (editingId !== player.id) return;
		const value = editingName.trim();
		cancelRename();
		if (!value || value.toLowerCase() === player.name) return;
		try {
			const updated = await patch(`/groups/${group.id}/players/${player.id}`, { name: value });
			players = players
				.map((p) => (p.id === player.id ? { ...p, name: updated.name } : p))
				.sort((a, b) => a.name.localeCompare(b.name, localeTag()));
			toast.success(t('toast.playerRenamed', { from: player.name, to: updated.name }));
			onchange();
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	/** @param {import('$lib/types.js').Player} updated */
	function profileSaved(updated) {
		players = players.map((p) => (p.id === updated.id ? updated : p));
		onchange();
	}

	/** @param {HTMLInputElement} node */
	function autofocus(node) {
		node.focus();
		node.select();
	}

	/** @param {import('$lib/types.js').Player} player */
	async function reactivate(player) {
		try {
			await patch(`/groups/${group.id}/players/${player.id}`, { active: true });
			players = players.map((p) => (p.id === player.id ? { ...p, active: true } : p));
			toast.success(t('toast.playerReactivated', { name: player.name }));
			onchange();
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	async function addVenue() {
		const value = newVenue.trim();
		if (!value) return;
		try {
			const created = await post(`/groups/${group.id}/venues`, { name: value });
			venues = [...venues, created].sort((a, b) => a.name.localeCompare(b.name, localeTag()));
			newVenue = '';
			toast.success(t('toast.venueAdded', { name: created.name }));
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	/** @param {import('$lib/types.js').Named} venue */
	async function removeVenue(venue) {
		try {
			await del(`/groups/${group.id}/venues/${venue.id}`);
		} catch (e) {
			toast.error(errorMessage(e));
			return;
		}
		venues = venues.filter((v) => v.id !== venue.id);
		if (form.default_venue_id === String(venue.id)) form.default_venue_id = '';
		if (group.default_venue_id === venue.id) onchange({ ...group, default_venue_id: null });
	}

	async function copyShareLink() {
		if (!shareUrl) return;
		try {
			await navigator.clipboard.writeText(shareUrl);
			toast.success(t('toast.linkCopied'));
		} catch {
			toast.error(t('toast.copyFailed'));
		}
	}

	async function rotateToken() {
		if (group.share_token) {
			const confirmed = await confirm({
				title: t('settings.rotateTitle'),
				description: t('settings.rotateBody'),
				confirmLabel: t('settings.rotateToken'),
				danger: true
			});
			if (!confirmed) return;
		}
		try {
			const updated = await post(`/groups/${group.id}/rotate-share-token`);
			toast.success(t('toast.tokenRotated'));
			onchange(updated);
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	async function removeGroup() {
		const confirmed = await confirm({
			title: t('settings.deleteGroup'),
			description: t('settings.deleteConfirmBody', { name: group.name }),
			confirmLabel: t('settings.deletePermanently'),
			challenge: group.name,
			danger: true
		});
		if (!confirmed) return;
		try {
			await del(`/groups/${group.id}`);
			leaving = true;
			await goto('/');
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}
</script>

<div class="settings">
	<div class="scol">
		<section class="card flex flex-col gap-5 bg-base-100 p-6">
			<h3 class="stitle">{t('settings.group')}</h3>
			<div class="block">
				<label class="blabel" for="s-name">{t('common.name')}</label>
				<input
					id="s-name"
					class="input w-full"
					maxlength="80"
					bind:value={form.name}
					aria-invalid={Boolean(fieldErrors.name)}
					aria-describedby={fieldErrors.name ? 's-name-error' : undefined}
				/>
				{#if fieldErrors.name}
					<span id="s-name-error" class="ferror">{fieldErrors.name}</span>
				{:else if form.name !== group.name}
					<span class="hint">{t('settings.renameMovesLink')}</span>
				{/if}
			</div>
			<div class="block">
				<label class="blabel" for="s-desc">{t('common.description')}</label>
				<input id="s-desc" class="input w-full" maxlength="500" bind:value={form.description} />
			</div>
		</section>

		<section class="card flex flex-col gap-4 bg-base-100 p-6">
			<h3 class="stitle">{t('settings.venues')}</h3>
			{#if venues.length}
				<div class="names">
					{#each venues as venue (venue.id)}
						<span class="nchip">
							{venue.name}
							<button
								type="button"
								class="nx hit-44"
								aria-label={t('settings.removeVenue', { name: venue.name })}
								onclick={() => removeVenue(venue)}
							>
								<Icon name="close" class="size-3.5" />
							</button>
						</span>
					{/each}
				</div>
			{/if}
			<div class="addrow">
				<input
					class="input input-sm min-w-0 flex-1"
					placeholder={t('settings.addPlaceholder')}
					bind:value={newVenue}
					onkeydown={(e) => {
						if (e.key === 'Enter') {
							e.preventDefault();
							addVenue();
						}
					}}
				/>
				<button class="btn btn-sm" disabled={!newVenue.trim()} onclick={addVenue}>
					{t('common.add')}
				</button>
			</div>

			{#if venues.length}
				<div class="block">
					<span class="blabel" id="dv-label">{t('settings.defaultVenue')}</span>
					<Select
						options={venueOptions}
						bind:value={() => form.default_venue_id, (value) => (form.default_venue_id = value ?? '')}
						placeholder={t('settings.noDefaultVenue')}
						clearable={form.default_venue_id !== ''}
						clearLabel={t('common.remove')}
						aria-labelledby="dv-label"
						class="w-full max-w-sm"
					/>
					<p class="hint">{t('settings.defaultVenueHint')}</p>
				</div>
			{/if}
		</section>

		<section class="card flex flex-col gap-5 bg-base-100 p-6">
			<h3 class="stitle">{t('settings.rules')}</h3>
			<div class="block">
				<span class="blabel">{t('settings.tracking')}</span>
				<SegmentedControl
					options={trackingLevelOptions()}
					value={form.default_tracking_level}
					label={t('settings.tracking')}
					onchange={(level) =>
						(form.default_tracking_level = /** @type {import('$lib/types.js').TrackingLevel} */ (level))}
				/>
			</div>

			<div
				class="block"
				role="group"
				aria-labelledby="s-points-label"
				aria-describedby={fieldErrors.points ? 's-points-error' : undefined}
			>
				<span class="blabel" id="s-points-label">{t('settings.points')}</span>
				<div class="points">
					<label class="pt">
						<span>{t('settings.winPoints')}</span>
						<input
							class="input input-sm"
							type="number"
							min="0"
							max={POINTS_MAX}
							step="1"
							bind:value={form.win_points}
							aria-invalid={Boolean(fieldErrors.points)}
						/>
					</label>
					<label class="pt">
						<span>{t('settings.drawPoints')}</span>
						<input
							class="input input-sm"
							type="number"
							min="0"
							max={POINTS_MAX}
							step="1"
							bind:value={form.draw_points}
							aria-invalid={Boolean(fieldErrors.points)}
						/>
					</label>
					<label class="pt">
						<span>{t('settings.lossPoints')}</span>
						<input
							class="input input-sm"
							type="number"
							min="0"
							max={POINTS_MAX}
							step="1"
							bind:value={form.loss_points}
							aria-invalid={Boolean(fieldErrors.points)}
						/>
					</label>
				</div>
				{#if fieldErrors.points}
					<span id="s-points-error" class="ferror">{fieldErrors.points}</span>
				{/if}
			</div>

			<div class="block">
				<label class="blabel" for="outfield-players">{t('settings.outfieldPlayers')}</label>
				<input
					id="outfield-players"
					class="input input-sm w-24"
					type="number"
					min="1"
					max={OUTFIELD_MAX}
					step="1"
					bind:value={form.outfield_players}
					aria-invalid={Boolean(fieldErrors.outfield)}
					aria-describedby={fieldErrors.outfield ? 's-outfield-error' : undefined}
				/>
				{#if fieldErrors.outfield}
					<span id="s-outfield-error" class="ferror">{fieldErrors.outfield}</span>
				{/if}
			</div>

			<div class="block">
				<span class="blabel" id="s-order-label">{t('settings.standingsOrder')}</span>
				<div class="vis" role="radiogroup" aria-labelledby="s-order-label">
					<button
						type="button"
						id="s-order-points"
						class="vis-opt"
						class:sel={form.standings_order === 'points'}
						role="radio"
						aria-checked={form.standings_order === 'points'}
						tabindex={form.standings_order === 'points' ? 0 : -1}
						onkeydown={(e) =>
							radioKeys(
								e,
								STANDINGS_ORDERS,
								form.standings_order,
								(v) => (form.standings_order = v),
								's-order'
							)}
						onclick={() => (form.standings_order = 'points')}
					>
						<span class="font-semibold">{t('settings.orderByPoints')}</span>
						<span class="vis-d">{t('settings.orderByPointsHint')}</span>
					</button>
					<button
						type="button"
						id="s-order-win_rate"
						class="vis-opt"
						class:sel={form.standings_order === 'win_rate'}
						role="radio"
						aria-checked={form.standings_order === 'win_rate'}
						tabindex={form.standings_order === 'win_rate' ? 0 : -1}
						onkeydown={(e) =>
							radioKeys(
								e,
								STANDINGS_ORDERS,
								form.standings_order,
								(v) => (form.standings_order = v),
								's-order'
							)}
						onclick={() => (form.standings_order = 'win_rate')}
					>
						<span class="font-semibold">{t('settings.orderByWinRate')}</span>
						<span class="vis-d">{t('settings.orderByWinRateHint')}</span>
					</button>
				</div>
			</div>
		</section>

	</div>
	<div class="scol">
		<section class="card flex flex-col gap-4 bg-base-100 p-6">
			<h3 class="stitle">{t('settings.players')}</h3>
			{#if players.length === 0}
				<p class="hint">{t('settings.noPlayers')}</p>
			{:else}
				<div class="names">
					{#each players as player (player.id)}
						{#if editingId === player.id}
							<span class="nchip editing">
								<input
									class="rename"
									aria-label={t('settings.renamePlayer', { name: player.name })}
									bind:value={editingName}
									use:autofocus
									onkeydown={(e) => {
										if (e.key === 'Enter') {
											e.preventDefault();
											renamePlayer(player);
										} else if (e.key === 'Escape') {
											cancelRename();
										}
									}}
									onblur={() => renamePlayer(player)}
								/>
							</span>
						{:else}
							<span class="nchip" class:off={!player.active}>
								<button
									type="button"
									class="nname"
									aria-label={t('settings.editProfile', { name: player.name })}
									onclick={() => profileModal?.open(player)}
								>
									<Avatar
										name={player.name}
										src={ownerPhotoUrl(group.id, player.id, player.photo_version)}
										size="1.375rem"
									/>
									{player.name}
								</button>
								<button
									type="button"
									class="nx edit hit-44"
									aria-label={t('settings.renamePlayer', { name: player.name })}
									onclick={() => startRename(player)}
								>
									<Icon name="edit" class="size-3.5" />
								</button>
								{#if !player.active}
									<button
										type="button"
										class="nx hit-44"
										aria-label={t('settings.reactivate', { name: player.name })}
										onclick={() => reactivate(player)}
									>
										<Icon name="restore" class="size-3.5" />
									</button>
								{/if}
							</span>
						{/if}
					{/each}
				</div>
				{#if players.some((p) => !p.active)}
					<p class="hint">{t('settings.inactiveHint')}</p>
				{/if}
			{/if}
			<div class="addrow">
				<input
					class="input input-sm min-w-0 flex-1"
					placeholder={t('settings.playerPlaceholder')}
					bind:value={newPlayer}
					onkeydown={(e) => {
						if (e.key === 'Enter') {
							e.preventDefault();
							addPlayer();
						}
					}}
				/>
				<button class="btn btn-sm" disabled={!newPlayer.trim()} onclick={addPlayer}>
					{t('common.add')}
				</button>
			</div>
		</section>

		<PlayerProfileModal
			bind:this={profileModal}
			groupId={group.id}
			{positions}
			onsaved={profileSaved}
			onremove={removePlayer}
		/>

	</div>
	<div class="scol">
		<section class="card flex flex-col gap-4 bg-base-100 p-6">
			<h3 class="stitle" id="s-vis-label">{t('group.visibility')}</h3>
			<div class="block">
				<div class="vis" role="radiogroup" aria-labelledby="s-vis-label">
					<button
						type="button"
						id="s-vis-public"
						class="vis-opt"
						class:sel={form.visibility === 'public'}
						role="radio"
						aria-checked={form.visibility === 'public'}
						tabindex={form.visibility === 'public' ? 0 : -1}
						onkeydown={(e) =>
							radioKeys(e, VISIBILITIES, form.visibility, (v) => (form.visibility = v), 's-vis')}
						onclick={() => (form.visibility = 'public')}
					>
						<Icon name="globe" class="size-5" />
						<span class="font-semibold">{t('group.public')}</span>
						<span class="vis-d">{t('group.publicHint')}</span>
					</button>
					<button
						type="button"
						id="s-vis-private"
						class="vis-opt"
						class:sel={form.visibility === 'private'}
						role="radio"
						aria-checked={form.visibility === 'private'}
						tabindex={form.visibility === 'private' ? 0 : -1}
						onkeydown={(e) =>
							radioKeys(e, VISIBILITIES, form.visibility, (v) => (form.visibility = v), 's-vis')}
						onclick={() => (form.visibility = 'private')}
					>
						<Icon name="lock" class="size-5" />
						<span class="font-semibold">{t('group.private')}</span>
						<span class="vis-d">{t('group.privateHint')}</span>
					</button>
				</div>
			</div>

			<div class="block">
				<span class="blabel">{t('settings.publicLink')}</span>
				{#if dirty && form.visibility !== group.visibility}
					<p class="hint">{t('settings.linkUnsavedHint')}</p>
				{/if}
				{#if shareUrl}
					<button type="button" class="sharelink" onclick={copyShareLink}>
						<span class="sharetext">{shareUrl}</span>
						<Icon name="copy" class="size-4 shrink-0" />
						<span class="sr-only">{t('common.copy')}</span>
					</button>
					{#if group.visibility === 'private'}
						<p class="hint">{t('settings.privateLinkHint')}</p>
						<button class="btn btn-sm self-start" onclick={rotateToken}>
							{t('settings.rotateToken')}
						</button>
					{/if}
				{:else}
					<p class="hint">{t('settings.noLinkYet')}</p>
					<button class="btn btn-sm self-start" onclick={rotateToken}>
						{t('settings.generateLink')}
					</button>
				{/if}
			</div>
		</section>

		<section class="card danger flex flex-col gap-4 bg-base-100 p-6">
			<h3 class="stitle text-error">{t('settings.dangerZone')}</h3>
			<p class="hint">
				{t('settings.deleteWarningPre')}
				<b>{t('settings.deleteWarningStrong')}</b>
				{t('settings.deleteWarningPost')}
			</p>
			<button class="btn btn-error btn-soft self-start" onclick={removeGroup}>
				{t('settings.deleteGroup')}
			</button>
		</section>
	</div>
</div>

{#if dirty || error}
	<SaveBar label={t('settings.saveChanges')}>
		{#snippet status()}
			{#if error}
				<span class="text-error" role="alert">{error}</span>
			{:else}
				<span class="text-base-content/65">{t('settings.unsaved')}</span>
			{/if}
		{/snippet}
		<button class="btn" disabled={saving || (!dirty && !error)} onclick={discard}>
			{t('settings.discard')}
		</button>
		<button class="btn btn-primary" disabled={saving || !dirty || invalid} onclick={save}>
			{saving ? t('common.saving') : t('settings.saveChanges')}
		</button>
	</SaveBar>
{/if}

<style>
	.settings {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(440px, 100%), 1fr));
		align-items: start;
		gap: 24px;
	}
	.scol {
		display: flex;
		min-width: 0;
		flex-direction: column;
		gap: 24px;
	}
	.stitle {
		font-size: 0.78rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-muted);
	}
	.block {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.ferror {
		font-size: 0.78rem;
		color: var(--color-error);
	}
	.vis {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 10px;
	}
	@media (max-width: 560px) {
		.vis {
			grid-template-columns: 1fr;
		}
	}
	.vis-opt {
		display: flex;
		flex-direction: column;
		gap: 3px;
		text-align: left;
		padding: 12px 14px;
		border-radius: var(--radius-field);
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		background: var(--color-base-100);
		color: var(--color-base-content);
		cursor: pointer;
	}
	.vis-opt.sel {
		border-color: var(--color-primary);
		background: color-mix(in oklch, var(--color-primary) 12%, transparent);
	}
	.vis-opt :global(svg) {
		margin-bottom: 2px;
		color: color-mix(in oklch, var(--color-base-content) 55%, transparent);
	}
	.vis-opt.sel :global(svg) {
		color: var(--ink-primary);
	}
	.vis-d {
		font-size: 0.74rem;
		line-height: 1.3;
		color: var(--ink-muted);
	}
	.points {
		display: flex;
		flex-wrap: wrap;
		gap: 10px;
	}
	.pt {
		display: flex;
		flex-direction: column;
		gap: 4px;
		font-size: 0.74rem;
		color: var(--ink-muted);
	}
	.pt input {
		width: 5rem;
	}
	.names {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}
	.nchip {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		min-height: 36px;
		padding: 3px 3px 3px 5px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		font-size: 0.82rem;
	}
	.nname {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		min-height: 28px;
		border: 0;
		background: none;
		font: inherit;
		color: inherit;
		cursor: pointer;
	}
	.nname:hover {
		color: var(--ink-primary);
	}
	.nchip.off {
		opacity: 0.55;
		border-style: dashed;
	}
	.nx {
		display: grid;
		place-items: center;
		width: 28px;
		height: 28px;
		border: 0;
		border-radius: 999px;
		background: none;
		color: var(--ink-muted);
		cursor: pointer;
	}
	.nx:hover {
		color: var(--color-error);
	}
	.nx.edit:hover {
		color: var(--ink-primary);
	}
	.nchip.editing {
		padding: 2px 4px;
		border-color: var(--color-primary);
	}
	.rename {
		width: 12ch;
		min-height: 26px;
		padding: 0 6px;
		border: 0;
		background: none;
		font: inherit;
		outline: none;
	}
	.addrow {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.danger {
		border-color: color-mix(in oklch, var(--color-error) 35%, transparent);
	}
	.sharelink {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		min-width: 0;
		min-height: 44px;
		padding: 8px 10px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		background: none;
		color: inherit;
		text-align: left;
		cursor: pointer;
	}
	.sharelink:hover {
		border-color: var(--color-primary);
	}
	.sharelink :global(svg) {
		color: var(--ink-muted);
	}
	.sharetext {
		min-width: 0;
		overflow-wrap: anywhere;
		font-family: var(--font-mono, ui-monospace, monospace);
		font-size: 0.76rem;
	}
</style>
