<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	const marks = { ok: 'check', warn: 'warning', error: 'alert', info: 'help' } as const;
	let {
		tone = 'info', icon, children
	}: { tone?: keyof typeof marks; icon?: IconName; children: Snippet } = $props();
</script>

<div class="message {tone}" role={tone === 'error' ? 'alert' : 'status'}>
	<Icon name={icon ?? marks[tone]} />
	<div>{@render children()}</div>
</div>

<style>
	.message {
		display: flex;
		align-items: flex-start;
		gap: 10px;
		padding: 12px 14px;
		border: 1px solid var(--line);
		border-radius: var(--radius-tile);
		background: var(--busy-bg);
		color: var(--busy-ink);
	}
	.message > div { min-width: 0; }
	.message > :global(svg) { flex: none; margin-top: 2px; }
	.message > div > :global(:last-child) { margin-bottom: 0; }
	.ok { background: var(--ok-bg); color: var(--ok-ink); }
	.warn { background: var(--needs-bg); color: var(--needs-ink); }
	.error { background: var(--bad-bg); color: var(--bad-ink); border-color: var(--bad-line); }
</style>
