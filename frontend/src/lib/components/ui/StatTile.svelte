<script lang="ts">
	let { label, value, note }: { label: string; value: string | number; note?: string } = $props();
</script>

<dl class="tile">
	<dt>{label}</dt>
	<dd>{value}</dd>
	{#if note}<dd class="note">{note}</dd>{/if}
</dl>

<style>
	.tile { min-width: 0; margin: 0; padding: 14px 16px; border: 1px solid var(--line); border-radius: var(--radius-tile); background: var(--surface); }
	dt, .note { color: var(--ink-muted); font: var(--text-xs)/1.5 var(--font-text); }
	dt { font-weight: 600; }
	dd { margin: 4px 0 0; font: 600 var(--tile-value-size, var(--text-stat))/1.15 var(--font-display); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
</style>
