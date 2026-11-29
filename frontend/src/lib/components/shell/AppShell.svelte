<script lang="ts">
	import { afterNavigate } from '$app/navigation';
	import { api } from '$lib/api';
	import { practiceState, setPractice } from '$lib/practice.svelte';
	import { refreshShell, shellState } from '$lib/shell.svelte';
	import type { Settings, UpdateInfo } from '$lib/types';
	import { onMount, tick, type Snippet } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import ConfirmDialog from '../ui/ConfirmDialog.svelte';
	import Dialog from '../ui/Dialog.svelte';
	import Icon from '../ui/Icon.svelte';
	import Notice from '../ui/Notice.svelte';
	import HelpDrawer from './HelpDrawer.svelte';
	import MakeVideoDialog from './MakeVideoDialog.svelte';
	import Sidebar from './Sidebar.svelte';

	let { children }: { children: Snippet } = $props();

	const compact = new MediaQuery('(width < 860px)');
	const menuId = $props.id();
	let menuOpen = $state(false);
	let helpOpen = $state(false);
	let makeOpen = $state(false);
	let confirmPractice = $state(false);
	let savingPractice = $state(false);
	let updateReady = $state(false);
	let notice = $state('');
	let startedMessage = $state<HTMLDivElement>();
	let practiceError = $state('');

	async function refreshUpdates() {
		try {
			const update = await api.get<UpdateInfo>('/updates');
			updateReady = update.behind > 0 && !update.problem;
		} catch {
			updateReady = false;
		}
	}

	onMount(() => {
		void refreshShell();
		void refreshUpdates();
		const shellTimer = setInterval(refreshShell, 30_000);
		const updateTimer = setInterval(refreshUpdates, 15 * 60_000);
		return () => {
			clearInterval(shellTimer);
			clearInterval(updateTimer);
		};
	});

	afterNavigate(() => {
		menuOpen = false;
		notice = '';
	});

	$effect(() => {
		if (!compact.current) menuOpen = false;
	});

	async function openFromMenu(kind: 'make' | 'help' | 'practice') {
		if (menuOpen) {
			menuOpen = false;
			await tick();
		}
		if (kind === 'make') makeOpen = true;
		else if (kind === 'help') helpOpen = true;
		else confirmPractice = true;
	}

	function onKeyDown(event: KeyboardEvent) {
		if (event.key !== '?' || event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
		const target = event.target as HTMLElement | null;
		if (target?.closest('input, textarea, select, [contenteditable]') || makeOpen || confirmPractice) return;
		if (!helpOpen && !menuOpen && target?.closest('dialog')) return;
		event.preventDefault();
		if (helpOpen) helpOpen = false;
		else void openFromMenu('help');
	}

	async function savePractice(next: boolean) {
		if (savingPractice) return;
		savingPractice = true;
		practiceError = '';
		try {
			const settings = await api.put<Settings>('/settings', { practice_mode: next });
			setPractice(settings.practice_mode);
		} catch (caught) {
			practiceError = caught instanceof Error ? caught.message : 'Practice mode could not be changed. Try again.';
			menuOpen = false;
		} finally {
			savingPractice = false;
		}
	}

	function togglePractice(next: boolean) {
		if (savingPractice) return;
		if (next) void savePractice(true);
		else void openFromMenu('practice');
	}

	async function started() {
		makeOpen = false;
		notice = 'Your video has been started. It will appear on Home under “Being made now”.';
		void refreshShell();
		await tick();
		startedMessage?.scrollIntoView({ block: 'nearest' });
	}
</script>

<svelte:window onkeydown={onKeyDown} />

{#snippet sidebar()}
	<Sidebar {updateReady} {savingPractice} onmake={() => void openFromMenu('make')}
		onhelp={() => void openFromMenu('help')} onpractice={togglePractice} />
{/snippet}

<div class="app">
	{#if compact.current}
		<header class="topbar">
			<a class="shell-brand" href="/"><span class="shell-mark"><Icon name="play" size={13} /></span>Shortsmith</a>
			<div class="quick">
				{#if shellState.needsYou > 0}
					<a class="needs-link" href="/videos" aria-label={`Videos needing approval: ${shellState.needsYou}`}>
						<span class="shell-count" aria-hidden="true">{shellState.needsYou}</span>
					</a>
				{/if}
				{#if practiceState.on}
					<span class="shell-count"><Icon name="play" size={11} /><span>Practice</span></span>
				{/if}
			</div>
			<button class="btn btn-small menu" type="button" aria-expanded={menuOpen} aria-controls={menuId}
				onclick={() => (menuOpen = true)}>Menu</button>
		</header>
		<div id={menuId}>
			<Dialog open={menuOpen} title="Menu" placement="left" onclose={() => (menuOpen = false)}>
				{@render sidebar()}
			</Dialog>
		</div>
	{:else}
		<div class="rail">{@render sidebar()}</div>
	{/if}

	<main>
		{#if notice || practiceError}
			<div class="shell-messages stack">
				{#if notice}<div bind:this={startedMessage}><Notice tone="ok">{notice}</Notice></div>{/if}
				{#if practiceError}<Notice tone="error">{practiceError}</Notice>{/if}
			</div>
		{/if}
		{@render children()}
	</main>
</div>

<MakeVideoDialog open={makeOpen} onclose={() => (makeOpen = false)} onstart={started} />
<HelpDrawer open={helpOpen} onClose={() => (helpOpen = false)} />
<ConfirmDialog open={confirmPractice} title="Turn practice mode off?"
	message="New videos will use real clips and cost real money."
	confirmLabel="Turn practice mode off" onclose={() => (confirmPractice = false)}
	onconfirm={() => void savePractice(false)} />

<style>
	.app { display: grid; grid-template-columns: var(--sidebar-w) minmax(0, 1fr); min-height: 100dvh; }
	.rail { align-self: start; position: sticky; top: 0; height: 100dvh; overflow: auto; }
	main { min-width: 0; padding: var(--page-pad); }
	.shell-messages { max-width: var(--page-max); margin: 0 auto var(--gap-cards); }
	.topbar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 8px;
		padding: 8px var(--page-pad-small);
		background: var(--side-bg);
		color: var(--side-ink-strong);
	}
	.quick { display: flex; gap: 6px; align-items: center; margin-inline-start: auto; }
	.needs-link { display: grid; place-items: center; text-decoration: none; }
	.needs-link .shell-count { padding-inline: 0; }
	.quick:empty { display: none; }
	.menu {
		margin-inline-start: auto;
		--btn-bg: var(--side-active);
		--btn-border: var(--side-control);
		--btn-ink: var(--side-ink-strong);
		--btn-hover: var(--side-control);
	}
	.quick:not(:empty) + .menu { margin-inline-start: 0; }
	@media (pointer: coarse) {
		.topbar .shell-brand, .needs-link { min-height: var(--h-lg); }
		.needs-link { min-width: var(--h-lg); }
	}
	@media (width < 860px) { .app { display: block; } }
	@media (width <= 860px) { main { padding: var(--page-pad-small); } }
</style>
