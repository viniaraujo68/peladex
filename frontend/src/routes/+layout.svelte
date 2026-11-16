<script>
	import './layout.css';
	import { onMount } from 'svelte';
	import { browser } from '$app/environment';
	import { navigating, page } from '$app/state';
	import { LocaleToggle } from '@viniaraujo68/plinth/i18n';
	import { loginUrl } from '@viniaraujo68/plinth/routing';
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
	import { auth, loadUser } from '$lib/stores/auth.svelte.js';
	import { user } from '$lib/user.js';
	import { i18n, t } from '$lib/i18n.svelte.js';
	import BrandMark from '$lib/components/BrandMark.svelte';

	let { children } = $props();

	setThemeContext(new ThemeContext(browser ? readThemePreference() : 'system'));
	setUserContext(user);

	onMount(loadUser);

	const routeId = $derived(page.route.id);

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
				<a href={loginUrl(page.url)} class="btn btn-sm btn-ghost">{t('nav.login')}</a>
			{/if}
			{#if routeId !== '/register'}
				<a href="/register" class="btn btn-sm btn-primary">{t('nav.register')}</a>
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
</style>
