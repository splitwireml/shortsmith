<script lang="ts">
	import type { Snippet } from 'svelte';
	import Button from './Button.svelte';
	import Dialog from './Dialog.svelte';

	let {
		open, title, message, confirmLabel, onconfirm, onclose, danger = false, children
	}: {
		open: boolean;
		title: string;
		message: string;
		confirmLabel: string;
		onconfirm: () => void;
		onclose: () => void;
		danger?: boolean;
		children?: Snippet;
	} = $props();

	function accept() {
		onconfirm();
		onclose();
	}
</script>

<Dialog {open} {title} {onclose}>
	<p>{message}</p>
	{@render children?.()}
	{#snippet footer()}
		<div class="row">
			<Button size="lg" data-dialog-focus onclick={onclose}>Cancel</Button>
			<Button size="lg" variant={danger ? 'danger' : 'primary'} onclick={accept}>{confirmLabel}</Button>
		</div>
	{/snippet}
</Dialog>

<style>
	p { margin: 0; color: var(--ink-2); }
	.row { justify-content: flex-end; }
</style>
