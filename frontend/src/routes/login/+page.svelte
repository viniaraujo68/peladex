<script>
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { auth, login } from '$lib/stores/auth.svelte.js';
	import { errorMessage, errorStatus } from '$lib/http.js';
	import { safeNext, withNext } from '@viniaraujo68/plinth/routing';
	import { t } from '$lib/i18n.svelte.js';

	let username = $state('');
	let password = $state('');
	let busy = $state(false);
	let error = $state('');

	const next = $derived(safeNext(page.url.searchParams.get('next')));

	$effect(() => {
		if (auth.ready && auth.user) goto(next ?? '/');
	});

	/** @param {SubmitEvent} ev */
	async function submit(ev) {
		ev.preventDefault();
		busy = true;
		error = '';
		try {
			await login(username.trim(), password);
			await goto(next ?? '/');
		} catch (e) {
			error = errorStatus(e) === 422 ? t('apiError.invalid_credentials') : errorMessage(e);
			busy = false;
		}
	}
</script>

<svelte:head><title>{t('title.login')}</title></svelte:head>

<div class="authbox card mx-auto mt-[6vh] max-w-[400px] gap-4 bg-base-100 p-6">
	<div>
		<h1 class="text-xl font-semibold tracking-tight">{t('auth.login')}</h1>
		<p class="mt-1 text-sm text-base-content/80">{t('auth.loginSubtitle')}</p>
	</div>

	{#if error}
		<div class="alert alert-soft alert-error">{error}</div>
	{:else if auth.sessionEnded}
		<div class="alert alert-soft alert-warning">{t('auth.sessionEnded')}</div>
	{/if}

	<form class="flex flex-col gap-3" onsubmit={submit}>
		<div class="flex flex-col gap-1.5">
			<label class="text-xs font-medium text-base-content/80" for="u">{t('auth.username')}</label>
			<input
				id="u"
				class="input w-full"
				bind:value={username}
				autocomplete="username"
				autocapitalize="none"
				autocorrect="off"
				spellcheck="false"
				required
			/>
		</div>
		<div class="flex flex-col gap-1.5">
			<label class="text-xs font-medium text-base-content/80" for="p">{t('auth.password')}</label>
			<input
				id="p"
				class="input w-full"
				type="password"
				bind:value={password}
				autocomplete="current-password"
				required
			/>
		</div>
		<button class="btn btn-primary mt-1" disabled={busy || !username.trim() || !password}>
			{busy ? t('auth.loggingIn') : t('auth.login')}
		</button>
	</form>

	<p class="text-center text-sm text-base-content/80">
		{t('auth.noAccount')}
		<a class="link-primary" href={withNext('/register', next)}>{t('auth.createOne')}</a>
	</p>
</div>
