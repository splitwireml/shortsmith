<script lang="ts">
	let {
		items, sunken = false
	}: {
		items: { label: string; value: string | number }[];
		sunken?: boolean;
	} = $props();
</script>

<dl class:sunken>
	{#each items as item (item.label)}
		<div>
			<dt>{item.label}</dt>
			<dd>{item.value}</dd>
		</div>
	{/each}
</dl>

<style>
	dl { margin: 0; font-size: var(--text-sm); }
	dl div { display: flex; justify-content: space-between; gap: 12px; padding-block: 6px; }
	dl div + div { border-top: 1px solid var(--line-soft); }
	.sunken { padding: 12px 14px; border-radius: var(--radius-tile); background: var(--bg); }
	.sunken div { border: 0; padding-block: 0; }
	.sunken div + div { margin-top: 8px; }
	dt { color: var(--ink-muted); }
	dd { margin: 0; text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
</style>
