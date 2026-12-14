<script>
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { confirm } from '@viniaraujo68/plinth/confirm';
	import { toast } from '@viniaraujo68/plinth/toast';
	import { auth, changePassword, logoutEverywhere } from '$lib/stores/auth.svelte.js';
	import { del, get, errorMessage } from '$lib/http.js';
	import { formatNumericDate } from '$lib/format.svelte.js';
	import { loginUrl } from '$lib/user.js';
	import { t } from '$lib/i18n.svelte.js';

	let current = $state('');
	let next = $state('');
	let confirmation = $state('');
	let busy = $state(false);
	let error = $state('');

	const mismatch = $derived(confirmation.length > 0 && next !== confirmation);
	const tooShort = $derived(next.length > 0 && next.length < 6);

	let grants = $state(
		/** @type {{ id: number, client_name: string, created_at: string }[]} */ ([])
	);

	$effect(() => {
		if (auth.ready && !auth.user) goto(loginUrl(page.url));
	});

	async function loadGrants() {
		try {
			grants = await get('/oauth/grants');
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	$effect(() => {
		if (auth.user) loadGrants();
	});

	/** @param {string} utc */
	function localDay(utc) {
		const moment = new Date(utc + 'Z');
		const pad = (/** @type {number} */ n) => String(n).padStart(2, '0');
		return `${moment.getFullYear()}-${pad(moment.getMonth() + 1)}-${pad(moment.getDate())}`;
	}

	/** @param {{ id: number, client_name: string }} grant */
	async function disconnect(grant) {
		const confirmed = await confirm({
			title: t('account.disconnectTitle', { client: grant.client_name }),
			description: t('account.disconnectBody', { client: grant.client_name }),
			confirmLabel: t('account.disconnect'),
			danger: true
		});
		if (!confirmed) return;
		try {
			await del(`/oauth/grants/${grant.id}`);
			grants = grants.filter((g) => g.id !== grant.id);
		} catch (e) {
			toast.error(errorMessage(e));
		}
	}

	/** @param {SubmitEvent} ev */
	async function submit(ev) {
		ev.preventDefault();
		if (mismatch || tooShort) return;
		busy = true;
		error = '';
		try {
			await changePassword(current, next);
			toast.success(t('account.passwordChanged'));
			grants = [];
			current = '';
			next = '';
			confirmation = '';
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	async function signOutEverywhere() {
		const confirmed = await confirm({
			title: t('account.logoutAllTitle'),
			description: t('account.logoutAllHint'),
			confirmLabel: t('account.logoutAll'),
			danger: true
		});
		if (!confirmed) return;
		try {
			await logoutEverywhere();
		} catch (e) {
			toast.error(errorMessage(e));
			return;
		}
		await goto('/');
	}
</script>

<svelte:head><title>{t('title.account')}</title></svelte:head>

{#if auth.user}
	<div class="mx-auto flex max-w-[520px] flex-col gap-4">
		<div>
			<h1 class="text-2xl font-semibold tracking-tight">{t('account.title')}</h1>
			<p class="mt-1 text-base-content/80">
				{t('account.subtitle', { name: auth.user.username })}
			</p>
		</div>

		<section class="card flex flex-col gap-3 bg-base-100 p-5">
			<h2 class="font-semibold">{t('account.changePassword')}</h2>
			{#if error}<div class="alert alert-soft alert-error">{error}</div>{/if}
			<form class="flex flex-col gap-3" onsubmit={submit}>
				<div class="flex flex-col gap-1.5">
					<label class="text-xs font-medium text-base-content/80" for="cp">
						{t('account.currentPassword')}
					</label>
					<input
						id="cp"
						class="input w-full"
						type="password"
						bind:value={current}
						autocomplete="current-password"
						required
					/>
				</div>
				<div class="flex flex-col gap-1.5">
					<label class="text-xs font-medium text-base-content/80" for="np">
						{t('account.newPassword')}
					</label>
					<input
						id="np"
						class="input w-full"
						type="password"
						bind:value={next}
						autocomplete="new-password"
						required
					/>
					{#if tooShort}
						<span class="text-xs text-error">{t('auth.passwordTooShort')}</span>
					{/if}
				</div>
				<div class="flex flex-col gap-1.5">
					<label class="text-xs font-medium text-base-content/80" for="cf">
						{t('account.confirmPassword')}
					</label>
					<input
						id="cf"
						class="input w-full"
						type="password"
						bind:value={confirmation}
						autocomplete="new-password"
						required
					/>
					{#if mismatch}
						<span class="text-xs text-error">{t('account.passwordMismatch')}</span>
					{/if}
				</div>
				<button
					class="btn btn-primary self-start"
					disabled={busy || !current || next.length < 6 || mismatch}
				>
					{busy ? t('common.saving') : t('common.save')}
				</button>
			</form>
		</section>

		{#if grants.length}
			<section class="card flex flex-col gap-3 bg-base-100 p-5">
				<h2 class="font-semibold">{t('account.connectedApps')}</h2>
				<ul class="flex flex-col gap-2">
					{#each grants as grant (grant.id)}
						<li class="flex items-center justify-between gap-3">
							<span class="min-w-0">
								<span class="block font-medium [overflow-wrap:anywhere]">{grant.client_name}</span>
								<span class="text-xs text-base-content/65">
									{t('account.connectedSince', {
										date: formatNumericDate(localDay(grant.created_at), true)
									})}
								</span>
							</span>
							<button class="btn btn-soft btn-error btn-sm" onclick={() => disconnect(grant)}>
								{t('account.disconnect')}
							</button>
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		<section class="card flex flex-col gap-3 bg-base-100 p-5">
			<h2 class="font-semibold">{t('account.sessions')}</h2>
			<p class="text-sm text-base-content/65">{t('account.logoutAllHint')}</p>
			<button class="btn btn-soft btn-error self-start" onclick={signOutEverywhere}>
				{t('account.logoutAll')}
			</button>
		</section>
	</div>
{/if}
