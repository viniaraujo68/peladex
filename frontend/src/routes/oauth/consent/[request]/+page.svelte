<script>
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { Skeleton } from '@viniaraujo68/plinth/components';
	import { loginUrl } from '$lib/user.js';
	import { auth } from '$lib/stores/auth.svelte.js';
	import { get, post, errorMessage } from '$lib/http.js';
	import { t } from '$lib/i18n.svelte.js';

	const requestId = $derived(/** @type {string} */ (page.params.request));

	let consent = $state(
		/** @type {{ client_name: string, redirect_host: string }|null} */ (null)
	);
	let busy = $state(false);
	let error = $state('');

	async function load() {
		try {
			consent = await get(`/oauth/requests/${requestId}`);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	$effect(() => {
		if (auth.ready && !auth.user) goto(loginUrl(page.url));
	});

	$effect(() => {
		if (requestId && auth.user) load();
	});

	/** @param {'approve'|'deny'} decision */
	async function decide(decision) {
		busy = true;
		error = '';
		try {
			const { redirect_to } = await post(`/oauth/requests/${requestId}/${decision}`);
			window.location.assign(redirect_to);
		} catch (e) {
			error = errorMessage(e);
			busy = false;
		}
	}
</script>

<svelte:head><title>{t('title.oauthConsent')}</title></svelte:head>

<div class="card mx-auto mt-[6vh] flex max-w-[440px] flex-col gap-4 bg-base-100 p-6">
	{#if error}
		<div class="alert alert-soft alert-error">{error}</div>
	{/if}
	{#if consent && auth.user}
		<div>
			<h1 class="text-xl font-semibold tracking-tight">
				{t('oauth.title', { client: consent.client_name })}
			</h1>
			<p class="mt-2 text-sm text-base-content/80">
				{t('oauth.body', { client: consent.client_name, name: auth.user.username })}
			</p>
			<p class="mt-2 text-sm text-base-content/65">
				{t('oauth.redirect', { host: consent.redirect_host })}
			</p>
		</div>
		<div class="flex flex-wrap gap-2">
			<button class="btn btn-primary" disabled={busy} onclick={() => decide('approve')}>
				{t('oauth.approve')}
			</button>
			<button class="btn btn-ghost" disabled={busy} onclick={() => decide('deny')}>
				{t('common.cancel')}
			</button>
		</div>
	{:else if !error}
		<div class="flex flex-col gap-3" role="status">
			<span class="sr-only">{t('common.loading')}</span>
			<Skeleton class="h-7 w-3/4" />
			<Skeleton class="h-3 w-full" />
			<Skeleton class="h-3 w-5/6" />
			<Skeleton class="h-3 w-1/2" />
		</div>
		<div class="flex flex-wrap gap-2">
			<button class="btn btn-primary" disabled>{t('oauth.approve')}</button>
			<button class="btn btn-ghost" disabled>{t('common.cancel')}</button>
		</div>
	{/if}
</div>
