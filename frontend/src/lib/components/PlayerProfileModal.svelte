<script>
	import { Avatar, Modal } from '@viniaraujo68/plinth/components';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { del, patch, put, errorMessage } from '$lib/http.js';
	import { t } from '$lib/i18n.svelte.js';
	import { ownerPhotoUrl, shrinkPhoto } from '$lib/photo.js';

	/**
	 * @type {{
	 *   groupId: number,
	 *   positionCodes: string[],
	 *   onsaved: (player: import('$lib/types.js').Player) => void
	 * }}
	 */
	let { groupId, positionCodes, onsaved } = $props();

	let modal = $state(/** @type {import('@viniaraujo68/plinth/components').Modal|undefined} */ (undefined));
	let player = $state(/** @type {import('$lib/types.js').Player|null} */ (null));
	let birthDate = $state('');
	let positions = $state(/** @type {string[]} */ ([]));
	let saving = $state(false);
	let photoBusy = $state(false);
	let error = $state('');

	const photoUrl = $derived(player ? ownerPhotoUrl(groupId, player.id, player.photo_version) : null);

	const today = new Date().toLocaleDateString('en-CA');

	/** @param {import('$lib/types.js').Player} target */
	export function open(target) {
		player = target;
		birthDate = target.birth_date ?? '';
		positions = [...target.positions];
		error = '';
		modal?.show();
	}

	/** @param {string} code */
	function toggle(code) {
		positions = positions.includes(code)
			? positions.filter((c) => c !== code)
			: [...positions, code];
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
			let content;
			try {
				content = await shrinkPhoto(file);
			} catch {
				error = t('settings.photoUnreadable');
				return;
			}
			const updated = await put(`/groups/${groupId}/players/${player.id}/photo`, { content });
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

	/** @param {SubmitEvent} event */
	async function save(event) {
		event.preventDefault();
		if (!player) return;
		saving = true;
		error = '';
		try {
			const updated = await patch(`/groups/${groupId}/players/${player.id}`, {
				birth_date: birthDate || null,
				positions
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
	<form id="player-profile" class="flex flex-col gap-5" onsubmit={save}>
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
				<span class="font-normal text-base-content/65">{t('common.optional')}</span>
			</label>
			<input id="p-birth" type="date" class="input w-full" max={today} bind:value={birthDate} />
			<p class="hint">{t('settings.birthDateHint')}</p>
		</div>
		<fieldset class="flex flex-col gap-1.5">
			<legend class="mb-1.5 text-xs font-medium text-base-content/80">
				{t('settings.positions')}
				<span class="font-normal text-base-content/65">{t('common.optional')}</span>
			</legend>
			<div class="positions">
				{#each positionCodes as code (code)}
					{@const rank = positions.indexOf(code) + 1}
					<button
						type="button"
						class="pos"
						class:on={rank > 0}
						aria-pressed={rank > 0}
						onclick={() => toggle(code)}
					>
						{#if rank > 0}<span class="rank">{rank}</span>{/if}
						{t(`position.${code}`)}
					</button>
				{/each}
			</div>
			<p class="hint">{t('settings.positionsHint')}</p>
		</fieldset>
	</form>

	{#snippet footer()}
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
	.positions {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
		gap: 6px;
	}
	.pos {
		display: flex;
		align-items: center;
		gap: 8px;
		min-height: 40px;
		padding: 6px 12px;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		background: none;
		font-size: 0.86rem;
		text-align: start;
		cursor: pointer;
	}
	.pos.on {
		border-color: var(--color-primary);
		color: var(--ink-primary);
	}
	.rank {
		display: grid;
		place-items: center;
		width: 20px;
		height: 20px;
		border-radius: 999px;
		background: var(--color-primary);
		color: var(--color-primary-content);
		font-size: 0.72rem;
		font-weight: 600;
	}
	.hint {
		font-size: 0.76rem;
		color: var(--ink-muted);
	}
</style>
