<script>
	import './layout.css';
	import { onMount } from 'svelte';
	import { browser } from '$app/environment';
	import { afterNavigate, goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { LocaleToggle } from '@viniaraujo68/plinth/i18n';
	import { withNext } from '@viniaraujo68/plinth/routing';
	import { NavigationProgress, TopBar } from '@viniaraujo68/plinth/shell';
	import {
		readThemePreference,
		setThemeContext,
		ThemeContext,
		ThemeController,
		ThemeToggle
	} from '@viniaraujo68/plinth/theme';
	import { Toaster } from '@viniaraujo68/plinth/toast';
	import { Confirmer } from '@viniaraujo68/plinth/confirm';
	import { setUserContext } from '@viniaraujo68/plinth/user';
	import { setSessionLostHandler } from '$lib/http.js';
	import { auth, endSession, loadUser } from '$lib/stores/auth.svelte.js';
	import { goingToLogin, goToLogin, returnPath, user } from '$lib/user.js';
	import { i18n, t } from '$lib/i18n.svelte.js';
	import BrandMark from '$lib/components/BrandMark.svelte';

	let { children } = $props();

	setThemeContext(new ThemeContext(browser ? readThemePreference() : 'system'));
	setUserContext(user);

	onMount(() => {
		setSessionLostHandler(() => {
			if (!endSession() && !goingToLogin()) return false;
			goToLogin(page.url);
			return true;
		});
		loadUser();
	});

	// A guard on plinth's loginUrl sends /login?next=<path> without the query; put the query back.
	afterNavigate(({ from, to }) => {
		if (!from?.url || to?.url.pathname !== '/login') return;
		const next = to.url.searchParams.get('next');
		const full = returnPath(from.url);
		if (next !== from.url.pathname || !full || full === next) return;
		goto(withNext('/login', full), { replaceState: true });
	});

	const routeId = $derived(page.route.id);
	const returnTo = $derived(
		routeId === '/login' || routeId === '/register'
			? page.url.searchParams.get('next')
			: returnPath(page.url)
	);

	/** @param {import('@viniaraujo68/plinth/theme').ThemePreference} preference */
	const themePreferenceLabel = (preference) => t(`theme.${preference}`);

	/**
	 * @param {import('@viniaraujo68/plinth/theme').ThemePreference} current
	 * @param {import('@viniaraujo68/plinth/theme').ThemePreference} next
	 */
	const themeLabel = (current, next) =>
		t('theme.switchTo', {
			current: themePreferenceLabel(current),
			next: themePreferenceLabel(next)
		});
</script>

<ThemeController />

<NavigationProgress active={navigating.to !== null} />

<TopBar class="site-nav" menuLabel={t('nav.accountMenu')} logoutLabel={t('nav.logout')}>
	{#snippet brand()}
		<a href="/" class="brand">
			<span class="logo"><BrandMark /></span>
			<span class="brand-name">Peladex</span>
		</a>
	{/snippet}
	{#snippet actions()}
		{#if auth.ready && !auth.user}
			{#if routeId !== '/login'}
				<a href={withNext('/login', returnTo)} class="btn btn-sm btn-ghost">{t('nav.login')}</a>
			{/if}
			{#if routeId !== '/register'}
				<a href={withNext('/register', returnTo)} class="btn btn-sm btn-primary">
					{t('nav.register')}
				</a>
			{/if}
		{/if}
		<LocaleToggle {i18n} label={t('nav.language')} />
		<ThemeToggle iconOnly preferenceLabel={themePreferenceLabel} label={themeLabel} />
	{/snippet}
	{#snippet menu()}
		<li><a href="/">{t('home.myGroups')}</a></li>
		<li><a href="/account">{t('nav.account')}</a></li>
	{/snippet}
</TopBar>

<main class="container page">
	{@render children()}
</main>

<Toaster
	class="site-toaster z-[80]"
	position="top-end"
	label={t('toast.region')}
	dismissLabel={t('common.close')}
/>

<Confirmer
	confirmLabel={t('common.confirm')}
	cancelLabel={t('common.cancel')}
	closeLabel={t('common.close')}
	challengeLabel={(value) => t('common.typeToConfirm', { value })}
/>

<style>
	.container {
		width: 100%;
		max-width: calc(var(--page-width) + 2 * var(--page-gutter));
		margin: 0 auto;
		padding: 0 var(--page-gutter);
	}
	:global(.site-nav) {
		--plinth-top-bar-width: calc(var(--page-width) + 2 * var(--page-gutter));
	}
	:global(.toast.site-toaster[data-edge='top'][popover]) {
		top: 4.5rem;
	}
	.brand {
		display: flex;
		align-items: center;
		gap: 10px;
	}
	.logo {
		display: grid;
		place-items: center;
		width: 34px;
		height: 34px;
		border-radius: var(--radius-field);
		background-color: var(--color-primary);
		color: var(--color-primary-content);
		font-size: 1.5rem;
		font-weight: 700;
	}
	.brand-name {
		font-weight: 700;
		font-size: 1.15rem;
		letter-spacing: -0.02em;
	}
	@media (max-width: 400px) {
		.brand-name {
			display: none;
		}
	}
	.page {
		padding-top: 32px;
		padding-bottom: 64px;
		overflow-x: clip;
	}
	@media (max-width: 560px) {
		.page {
			padding-top: 16px;
		}
	}
</style>
