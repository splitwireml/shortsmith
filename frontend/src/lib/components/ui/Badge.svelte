<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	let {
		tone = 'neutral', mark = 'dot', children
	}: {
		tone?: 'needs' | 'busy' | 'ok' | 'bad' | 'neutral';
		mark?: 'dot' | IconName | 'none';
		children: Snippet;
	} = $props();
</script>

<span class="badge badge-{tone}">
	{#if mark === 'dot'}
		<span class="dot" aria-hidden="true"></span>
	{:else if mark !== 'none'}
		<Icon name={mark} size={12} weight={3} />
	{/if}
	{@render children()}
</span>

<style>
	.dot { inline-size: 6px; block-size: 6px; border-radius: var(--radius-pill); background: var(--badge-mark); }
</style>
