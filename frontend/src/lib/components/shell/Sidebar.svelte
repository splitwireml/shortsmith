<script lang="ts">
	import { page } from '$app/state';
	import type { IconName } from '$lib/icons';
	import { practiceState } from '$lib/practice.svelte';
	import { shellState } from '$lib/shell.svelte';
	import Button from '../ui/Button.svelte';
	import Icon from '../ui/Icon.svelte';
	import Meter from '../ui/Meter.svelte';
	import Money from '../ui/Money.svelte';
	import Switch from '../ui/Switch.svelte';

	let {
		updateReady, savingPractice, onmake, onhelp, onpractice
	}: {
		updateReady: boolean;
		savingPractice: boolean;
		onmake: () => void;
		onhelp: () => void;
		onpractice: (next: boolean) => void;
	} = $props();

	const main: { href: string; label: string; icon: IconName }[] = [
		{ href: '/', label: 'Home', icon: 'home' },
		{ href: '/pipelines', label: 'Recipes', icon: 'recipes' },
		{ href: '/videos', label: 'Videos', icon: 'videos' },
		{ href: '/analytics', label: 'Analytics', icon: 'analytics' },
		{ href: '/costs', label: 'Money spent', icon: 'money' },
		{ href: '/insights', label: 'Lessons', icon: 'lessons' }
	];

	function current(href: string) {
		const path = page.url.pathname;
		return path === href || (href !== '/' && path.startsWith(`${href}/`)) ? 'page' : undefined;
	}
</script>

{#snippet navLink(href: string, label: string, icon: IconName)}
	<a class="nav-item" {href} aria-current={current(href)}
		aria-label={href === '/videos' && shellState.needsYou > 0 ? `Videos, ${shellState.needsYou} needing approval` : undefined}>
		<Icon name={icon} />
		<span>{label}</span>
		{#if href === '/videos' && shellState.needsYou > 0}
			<span class="shell-count" aria-hidden="true">{shellState.needsYou}</span>
		{/if}
	</a>
{/snippet}

<nav class="sidebar" aria-label="Main">
	<a class="shell-brand" href="/"><span class="shell-mark"><Icon name="play" size={13} /></span>Shortsmith</a>
	<Button
		id="make-video"
		class="make"
		variant="primary"
		size="lg"
		icon="plus"
		href={shellState.hasRecipes === false ? '/pipelines/new' : undefined}
		onclick={shellState.hasRecipes === false ? undefined : onmake}
	>Make a video</Button>
	<div class="links">
		{#each main as link (link.href)}
			{@render navLink(link.href, link.label, link.icon)}
		{/each}
	</div>
	<div class="links secondary">
		{@render navLink('/settings', 'Settings', 'settings')}
		<button type="button" class="nav-item" onclick={onhelp} aria-keyshortcuts="?">
			<Icon name="help" />Help<kbd aria-hidden="true">?</kbd>
		</button>
		{#if !shellState.onboardingDone}
			{@render navLink('/setup', 'Setup guide', 'check')}
		{/if}
	</div>

	<div class="bottom">
		{#if updateReady}
			<a href="/settings?tab=app-updates&highlight=app-updates">A new version is ready</a>
		{/if}
		{#if shellState.month}
			<a class="budget" href="/costs">
				<div class="amount">
					<span>This month</span>
					<strong><Money usd={shellState.month.spent_usd} /> of <Money usd={shellState.month.budget_usd} /></strong>
				</div>
				{#if shellState.month.budget_usd > 0}
					<Meter value={shellState.month.spent_usd} max={shellState.month.budget_usd}
						label="This month's budget used" tone="accent" size="sm" />
				{:else}
					<span class="zero-budget">Paid steps are blocked.</span>
				{/if}
			</a>
		{/if}
		<div class="amount" class:practice-on={practiceState.on}>
			<span>{practiceState.on ? 'Practice mode is on' : 'Practice mode'}</span>
			<Switch
				checked={practiceState.on}
				label="Practice mode"
				dark
				size="sm"
				disabled={!practiceState.known}
				busy={savingPractice}
				onchange={onpractice}
			/>
		</div>
	</div>
</nav>

<style>
	.sidebar {
		display: flex;
		flex-direction: column;
		gap: 22px;
		min-height: 100%;
		padding: 20px 14px;
		background: var(--side-bg);
		color: var(--side-ink);
	}
	.sidebar .shell-brand { padding-inline: 8px; }
	.sidebar :global(.make) {
		--btn-bg: var(--accent);
		--btn-ink: var(--accent-ink);
		--btn-border: var(--accent);
		--btn-hover: color-mix(in srgb, var(--accent) 90%, var(--surface));
		font-size: var(--text-base);
	}
	.links { display: grid; gap: 2px; }
	.secondary { padding-top: 14px; border-top: 1px solid var(--side-line); }
	.nav-item {
		display: flex;
		align-items: center;
		gap: 10px;
		min-height: var(--h-md);
		padding: 0 10px;
		border: 0;
		border-radius: var(--radius-nav);
		color: var(--side-ink);
		background: transparent;
		text-decoration: none;
		font-size: var(--text-sm);
		font-weight: 500;
		cursor: pointer;
	}
	.nav-item:hover, .nav-item[aria-current='page'] { background: var(--side-active); color: var(--side-ink-strong); }
	.nav-item[aria-current='page'] { font-weight: 600; }
	.nav-item .shell-count, kbd { margin-left: auto; }
	kbd {
		display: grid;
		place-items: center;
		width: var(--key-hint);
		height: var(--key-hint);
		border: 1px solid var(--side-control);
		border-radius: var(--radius-key);
		font: 600 var(--text-compact) var(--font-text);
		color: var(--side-muted);
	}
	.bottom {
		display: grid;
		gap: 14px;
		margin-top: auto;
		padding: 14px 10px 4px;
		border-top: 1px solid var(--side-line);
		font-size: var(--text-xs);
		color: var(--side-muted);
	}
	.bottom a { color: var(--side-ink); }
	.budget { display: grid; gap: 8px; text-decoration: none; }
	.budget:hover .amount { text-decoration: underline; }
	.zero-budget { color: var(--side-muted); }
	.amount { display: flex; align-items: center; justify-content: space-between; gap: 8px; color: var(--side-muted); }
	.amount > span:first-child { white-space: nowrap; }
	.amount strong { color: var(--side-ink-strong); font-weight: 600; font-variant-numeric: tabular-nums; text-align: right; }
	.practice-on { color: var(--needs-side-bg); font-weight: 600; }
	@media (pointer: coarse) { .nav-item { min-height: var(--h-lg); } }
</style>
