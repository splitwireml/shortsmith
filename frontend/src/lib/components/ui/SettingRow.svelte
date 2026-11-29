<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		label, hint, id, labelId, inputId, children
	}: {
		label: string;
		hint?: string;
		id?: string;
		labelId?: string;
		inputId?: string;
		children: Snippet;
	} = $props();
</script>

<div class="setting" {id}>
	<div class="words">
		{#if inputId}<label id={labelId} for={inputId}>{label}</label>
		{:else}<span id={labelId}>{label}</span>{/if}
		{#if hint}<p>{hint}</p>{/if}
	</div>
	<div class="control">{@render children()}</div>
</div>

<style>
	.setting { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 24px; padding: 16px 0; border-top: 1px solid var(--line-soft); }
	.words { flex: 1 1 300px; min-width: 0; font-size: var(--text-sm); font-weight: 600; }
	.words p { margin: 2px 0 0; color: var(--ink-muted); font-size: var(--text-xs); font-weight: 400; }
	.control { flex: 1 1 200px; max-width: 240px; }
</style>
