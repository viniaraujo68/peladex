<script>
	import { Avatar, Modal } from '@viniaraujo68/plinth/components';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { del, patch, put, errorMessage } from '$lib/http.js';
	import { t } from '$lib/i18n.svelte.js';
	import { ownerPhotoUrl, shrinkPhoto } from '$lib/photo.js';
	import { FIELD_ROWS, positionSide } from '$lib/positions.js';
	import PitchField from './PitchField.svelte';

	/**
	 * @type {{
	 *   groupId: number,
	 *   positions: import('$lib/types.js').Position[],
	 *   onsaved: (player: import('$lib/types.js').Player) => void,
	 *   onremove: (player: import('$lib/types.js').Player) => Promise<boolean>
	 * }}
	 */
	let { groupId, positions, onsaved, onremove } = $props();

	let modal = $state(/** @type {import('@viniaraujo68/plinth/components').Modal|undefined} */ (undefined));
	let player = $state(/** @type {import('$lib/types.js').Player|null} */ (null));
	let birthDate = $state('');
	let chosen = $state(/** @type {string[]} */ ([]));
	let saving = $state(false);
	let photoBusy = $state(false);
	let error = $state('');

	const field = $derived(
		FIELD_ROWS.flatMap((line) =>
			positions.filter((position) => position.line === line).map((position) => position.code)
		)
	);

	const photoUrl = $derived(player ? ownerPhotoUrl(groupId, player.id, player.photo_version) : null);

	const today = new Date().toLocaleDateString('en-CA');

	/** @param {import('$lib/types.js').Player} target */
	export function open(target) {
		player = target;
		birthDate = target.birth_date ?? '';
		chosen = [...target.positions];
		error = '';
		modal?.show();
	}

	/** @param {string} code */
	function toggle(code) {
		chosen = chosen.includes(code) ? chosen.filter((c) => c !== code) : [...chosen, code];
	}

	/** @param {import('$lib/types.js').Player} updated */
	function photoChanged(updated) {
		player = updated;
		onsaved(updated);
	}

	/** @param {Event & { currentTarget: HTMLInputElement }} event */
	async function choosePhoto(event) {
		const input = event.currentTarget;
		const file = input.files?.[0];
		input.value = '';
		if (!file || !player) return;
		photoBusy = true;
		error = '';
		try {
			let photo;
			try {
				photo = await shrinkPhoto(file);
			} catch {
				error = t('settings.photoUnreadable');
				return;
			}
			const updated = await put(`/groups/${groupId}/players/${player.id}/photo`, photo);
			toast.success(t('toast.photoSaved', { name: updated.name }));
			photoChanged(updated);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			photoBusy = false;
		}
	}

	async function removePhoto() {
		if (!player) return;
		photoBusy = true;
		error = '';
		try {
			const updated = await del(`/groups/${groupId}/players/${player.id}/photo`);
			toast.success(t('toast.photoRemoved', { name: updated.name }));
			photoChanged(updated);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			photoBusy = false;
		}
	}

	async function remove() {
		if (player && (await onremove(player))) modal?.close();
	}

	/** @param {SubmitEvent} event */
	async function save(event) {
		event.preventDefault();
		if (!player) return;
		saving = true;
		error = '';
		try {
			const updated = await patch(`/groups/${groupId}/players/${player.id}`, {
				birth_date: birthDate || null,
				positions: chosen
			});
			toast.success(t('toast.profileSaved', { name: updated.name }));
			onsaved(updated);
			modal?.close();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			saving = false;
		}
	}
</script>

<Modal
	bind:this={modal}
	title={player ? t('settings.editProfile', { name: player.name }) : ''}
	closeLabel={t('common.close')}
	class="max-w-[460px]"
>
	<form id="player-profile" class="flex flex-col gap-4" onsubmit={save}>
		{#if error}<div class="alert alert-soft alert-error">{error}</div>{/if}
		{#if player}
			<div class="photo">
				<Avatar name={player.name} src={photoUrl} size="4rem" />
				<div class="flex flex-wrap gap-2">
					<label class="btn btn-sm" class:btn-disabled={photoBusy}>
						{player.photo_version ? t('settings.changePhoto') : t('settings.choosePhoto')}
						<input
							type="file"
							accept="image/*"
							class="sr-only"
							disabled={photoBusy}
							onchange={choosePhoto}
						/>
					</label>
					{#if player.photo_version}
						<button
							type="button"
							class="btn btn-ghost btn-sm"
							disabled={photoBusy}
							onclick={removePhoto}
						>
							{t('settings.removePhoto')}
						</button>
					{/if}
				</div>
			</div>
		{/if}
		<div class="flex flex-col gap-1.5">
			<label class="text-xs font-medium text-base-content/80" for="p-birth">
				{t('settings.birthDate')}
			</label>
			<input id="p-birth" type="date" class="input w-full" max={today} bind:value={birthDate} />
		</div>
		<fieldset>
			<legend class="sr-only">{t('settings.positions')}</legend>
			<PitchField color="var(--color-primary)" --pitch-box-height="46px">
				<div class="spots">
					{#each field as code (code)}
						{@const rank = chosen.indexOf(code) + 1}
						<button
							type="button"
							class="spot"
							class:on={rank > 0}
							aria-pressed={rank > 0}
							style:grid-column={positionSide(code) + 1}
							onclick={() => toggle(code)}
						>
							<span class="dot">{rank > 0 ? rank : ''}</span>
							<span class="spot-name">{t(`position.${code}`)}</span>
						</button>
					{/each}
				</div>
			</PitchField>
		</fieldset>
	</form>

	{#snippet footer()}
		{#if player?.active}
			<button type="button" class="btn btn-ghost text-error me-auto" onclick={remove}>
				{t('settings.removePlayer')}
			</button>
		{/if}
		<button type="button" class="btn" onclick={() => modal?.close()}>
			{t('common.cancel')}
		</button>
		<button type="submit" form="player-profile" class="btn btn-primary" disabled={saving}>
			{saving ? t('common.saving') : t('common.save')}
		</button>
	{/snippet}
</Modal>

<style>
	.photo {
		display: flex;
		align-items: center;
		gap: 14px;
	}
	.spots {
		position: relative;
		flex: 1;
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		align-content: space-between;
		gap: 2px 6px;
		padding: 52px 0 4px;
	}
	.spot {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 2px;
		min-height: 44px;
		padding: 0;
		border: 0;
		background: none;
		color: inherit;
		font: inherit;
		cursor: pointer;
	}
	.dot {
		display: grid;
		place-items: center;
		width: 30px;
		height: 30px;
		border: 2px dashed color-mix(in oklab, var(--color-primary) 55%, var(--color-base-content));
		border-radius: 999px;
		background: var(--color-base-100);
		font-size: 0.86rem;
		font-weight: 700;
	}
	.spot.on .dot {
		border: 2px solid var(--color-base-100);
		background: var(--color-primary);
		color: var(--color-primary-content);
		box-shadow: 0 0 0 2px var(--color-primary);
	}
	.spot-name {
		font-size: 0.72rem;
		font-weight: 600;
		line-height: 1.15;
		text-align: center;
	}
	.spot.on .spot-name {
		color: var(--ink-primary);
	}
</style>
