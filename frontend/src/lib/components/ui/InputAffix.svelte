<script lang="ts">
	import type { HTMLInputAttributes } from 'svelte/elements';

	let { prefix, suffix, value = $bindable(), ...attributes }: Omit<HTMLInputAttributes, 'value'> & {
		prefix?: string;
		suffix?: string;
		value?: string | number;
	} = $props();
</script>

<span class="affix">
	{#if prefix}<span class="prefix" aria-hidden="true">{prefix}</span>{/if}
	<input {...attributes} bind:value />
	{#if suffix}<span class="suffix" aria-hidden="true">{suffix}</span>{/if}
</span>

<style>
	.affix { display: flex; align-items: center; max-width: 34rem; border: 1px solid var(--line-control); border-radius: var(--radius-control); background: var(--surface); color: var(--ink-muted); }
	.affix:has(input:focus-visible) { outline: var(--focus); outline-offset: 2px; }
	.prefix, .suffix { flex: none; white-space: nowrap; }
	.prefix { padding-left: 12px; }
	.suffix { padding-right: 12px; }
	input { min-width: 0; border: 0; background: transparent; }
	input:focus-visible { outline: none; }
	.prefix + input { padding-left: 6px; }
</style>
