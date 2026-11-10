<script>
	import './layout.css';
	import { onMount } from 'svelte';
	import { browser } from '$app/environment';
	import { goto } from '$app/navigation';
	import { navigating } from '$app/stores';
	import { page } from '$app/state';
	import { Dropdown } from '@viniaraujo68/plinth/components';
	import {
		readThemePreference,
		setThemeContext,
		ThemeContext,
		ThemeController,
		ThemeToggle
	} from '@viniaraujo68/plinth/theme';
	import { Toaster } from '@viniaraujo68/plinth/toast';
	import { Confirmer } from '@viniaraujo68/plinth/confirm';
	import { auth, loadUser, logout } from '$lib/stores/auth.svelte.js';
	import { loginUrl } from '$lib/nav.js';
	import { i18n, setLocale, t } from '$lib/i18n.svelte.js';
	import BrandMark from '$lib/components/BrandMark.svelte';

	let { children } = $props();

	setThemeContext(new ThemeContext(browser ? readThemePreference() : 'system'));

	onMount(loadUser);

	const routeId = $derived(page.route.id);
	const initial = $derived(auth.user?.username.charAt(0).toUpperCase() ?? '');

	/** @type {ReturnType<typeof Dropdown>|undefined} */
	let accountMenu = $state();

	async function signOut() {
		accountMenu?.close();
		await logout();
		await goto('/');
	}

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

	const GRACE_MS = 150;
	let showProgress = $state(false);

	$effect(() => {
		if (!$navigating) {
			showProgress = false;
			return;
		}
		const timer = setTimeout(() => (showProgress = true), GRACE_MS);
		return () => clearTimeout(timer);
	});
</script>

<ThemeController />

{#if showProgress}
	<div class="navbar-progress" aria-hidden="true"><span></span></div>
{/if}

{#snippet brandMark(collapsed = false)}
	<a href="/" class="brand">
		<span class="logo"><BrandMark label={collapsed ? 'Peladex' : undefined} /></span>
		{#if !collapsed}<span class="brand-name">Peladex</span>{/if}
	</a>
{/snippet}

{#snippet langToggle()}
	<div class="lang" role="group" aria-label={t('nav.language')}>
		<button
			class="lang-opt"
			class:sel={i18n.locale === 'pt'}
			aria-pressed={i18n.locale === 'pt'}
			title={t('nav.switchToPt')}
			onclick={() => setLocale('pt')}>PT</button
		>
		<button
			class="lang-opt"
			class:sel={i18n.locale === 'en'}
			aria-pressed={i18n.locale === 'en'}
			title={t('nav.switchToEn')}
			onclick={() => setLocale('en')}>EN</button
		>
	</div>
{/snippet}

<header class="site-nav">
	<div class="container site-nav-inner">
		{@render brandMark()}
		<div class="site-nav-right">
			{#if auth.ready && !auth.user}
				{#if routeId !== '/login'}
					<a href={loginUrl(page.url)} class="btn btn-sm btn-ghost">{t('nav.login')}</a>
				{/if}
				{#if routeId !== '/register'}
					<a href="/register" class="btn btn-sm btn-primary">{t('nav.register')}</a>
				{/if}
			{/if}
			{@render langToggle()}
			<ThemeToggle iconOnly preferenceLabel={themePreferenceLabel} label={themeLabel} />
			{#if auth.user}
				<Dropdown
					bind:this={accountMenu}
					class="account-trigger"
					aria-label={t('nav.accountMenu')}
					title={auth.user.username}
					panelClass="dropdown menu account-menu rounded-box bg-base-100 p-2 shadow-lg"
				>
					<span class="avatar-initial" aria-hidden="true">{initial}</span>
					{#snippet content()}
						<li class="menu-title account-name">{auth.user?.username}</li>
						<li><a href="/" onclick={() => accountMenu?.close()}>{t('home.myGroups')}</a></li>
						<li><a href="/account" onclick={() => accountMenu?.close()}>{t('nav.account')}</a></li>
						<li><button type="button" onclick={signOut}>{t('nav.logout')}</button></li>
					{/snippet}
				</Dropdown>
			{/if}
		</div>
	</div>
</header>

<main class="container page">
	{@render children()}
</main>

<Toaster
	class="z-[80]"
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
		max-width: 1080px;
		margin: 0 auto;
		padding: 0 20px;
	}
	.navbar-progress {
		position: fixed;
		top: 0;
		left: 0;
		right: 0;
		z-index: 60;
		height: 2px;
		overflow: hidden;
		background: transparent;
		pointer-events: none;
	}
	.navbar-progress span {
		display: block;
		width: 40%;
		height: 100%;
		border-radius: 0 2px 2px 0;
		background: linear-gradient(90deg, transparent, var(--color-primary));
		animation: navbar-progress-sweep 1.1s ease-in-out infinite;
	}
	@keyframes navbar-progress-sweep {
		from {
			transform: translateX(-100%);
		}
		to {
			transform: translateX(250%);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.navbar-progress span {
			width: 100%;
			animation: none !important;
			background: var(--color-primary);
		}
	}
	.site-nav {
		position: sticky;
		top: 0;
		z-index: 50;
		background: color-mix(in oklch, var(--color-base-100) 82%, transparent);
		backdrop-filter: blur(12px);
		border-bottom: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
	}
	.site-nav-inner {
		display: flex;
		align-items: center;
		justify-content: space-between;
		height: 64px;
	}
	.site-nav-right {
		display: flex;
		align-items: center;
		gap: 12px;
	}
	@media (max-width: 560px) {
		.site-nav-right {
			gap: 8px;
		}
	}
	@media (max-width: 400px) {
		.site-nav .brand-name {
			display: none;
		}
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
	.lang {
		display: flex;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 15%, transparent);
		border-radius: var(--radius-field);
		overflow: hidden;
		background: var(--color-base-100);
	}
	.lang-opt {
		background: none;
		border: none;
		color: color-mix(in oklch, var(--color-base-content) 65%, transparent);
		font-family: inherit;
		font-size: 0.72rem;
		font-weight: 600;
		letter-spacing: 0.04em;
		padding: 6px 9px;
		cursor: pointer;
	}
	.lang-opt:hover:not(.sel) {
		color: var(--color-base-content);
	}
	.lang-opt.sel {
		background: color-mix(in oklch, var(--color-primary) 14%, transparent);
		color: var(--ink-primary);
	}
	:global(.account-trigger) {
		display: grid;
		place-items: center;
		width: 34px;
		height: 34px;
		padding: 0;
		border: none;
		border-radius: 999px;
		background: var(--color-primary);
		color: var(--color-primary-content);
		font: inherit;
		font-size: 0.85rem;
		font-weight: 600;
		cursor: pointer;
	}
	:global(.account-trigger:focus-visible) {
		outline: 2px solid var(--color-primary);
		outline-offset: 2px;
	}
	:global(.account-menu) {
		width: 13rem;
		border: 1px solid color-mix(in oklch, var(--color-base-content) 12%, transparent);
	}
	:global(.account-menu .account-name) {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.page {
		padding-top: 32px;
		padding-bottom: 64px;
		overflow-x: clip;
	}
</style>
