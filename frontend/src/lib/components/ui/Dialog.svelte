<script lang="ts">
	import type { Snippet } from 'svelte';
	import Button from './Button.svelte';

	const titleId = $props.id();
	let {
		open, title, children, footer, onclose, busy = false, placement = 'center'
	}: {
		open: boolean;
		title: string;
		children: Snippet;
		footer?: Snippet;
		onclose: () => void;
		busy?: boolean;
		placement?: 'center' | 'left' | 'right';
	} = $props();

	let element: HTMLDialogElement;
	let pressedOutside = false;

	$effect(() => {
		if (open && !element.open) {
			element.showModal();
			element.querySelector<HTMLElement>('[data-dialog-focus]')?.focus();
		} else if (!open && element.open) {
			element.close();
		}
	});

	function requestClose() {
		if (!busy) onclose();
	}

	function outside(event: MouseEvent) {
		if (event.target !== element) return false;
		const rect = element.getBoundingClientRect();
		return event.clientX < rect.left || event.clientX >= rect.right ||
			event.clientY < rect.top || event.clientY >= rect.bottom;
	}
</script>

<dialog
	bind:this={element}
	class={placement}
	aria-labelledby={titleId}
	aria-busy={busy || undefined}
	oncancel={(event) => { event.preventDefault(); requestClose(); }}
	onpointerdown={(event) => (pressedOutside = outside(event))}
	onclick={(event) => { if (pressedOutside && outside(event)) requestClose(); }}
>
	<header>
		<h2 id={titleId}>{title}</h2>
		<Button variant="link" size="lg" icon="x" aria-label={`Close ${title.toLowerCase()}`} disabled={busy} onclick={requestClose} />
	</header>
	<div class="body">{@render children()}</div>
	{#if footer}<footer>{@render footer()}</footer>{/if}
</dialog>

<style>
	dialog {
		width: min(var(--panel-w), calc(100% - 2 * var(--page-pad-small)));
		max-height: calc(100dvh - 2 * var(--page-pad-small));
		max-width: none;
		padding: var(--panel-pad);
		border: 1px solid var(--line);
		border-radius: var(--radius-card);
		background: var(--surface);
		color: var(--ink);
	}
	dialog::backdrop { background: var(--scrim); }
	header { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; }
	h2 { margin: 0; font-size: var(--text-panel); line-height: 1.2; letter-spacing: -0.01em; }
	header :global(button) { width: var(--h-lg); margin: -8px -10px -8px 0; color: var(--ink-muted); }
	footer { margin-top: 20px; }
	.right, .left {
		inset: 0 0 0 auto;
		width: min(var(--panel-w), 100%);
		height: 100dvh;
		max-height: none;
		margin: 0;
		border: 0;
		border-radius: 0;
	}
	.left { inset: 0 auto 0 0; width: min(var(--sidebar-w), 100%); padding: 0; background: var(--side-bg); }
	.left header { position: absolute; inset: 12px 16px auto auto; margin: 0; }
	.left h2 { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
	.left header :global(button) { color: var(--side-ink-strong); }
	.left .body { min-height: 100%; display: grid; }
	@media (prefers-reduced-motion: no-preference) {
		.left[open] { animation: slide-in 160ms ease-out; --slide-from: -100%; }
		.right[open] { animation: slide-in 160ms ease-out; --slide-from: 100%; }
	}
	@keyframes slide-in { from { transform: translateX(var(--slide-from)); } }
</style>
