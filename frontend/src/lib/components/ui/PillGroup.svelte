<script lang="ts">
	let {
		items, selected, onselect, label, id
	}: {
		items: { id: string; label: string; count?: number }[];
		selected: string;
		onselect: (id: string) => void;
		label: string;
		id?: string;
	} = $props();
</script>

<div class="pills" role="group" aria-label={label} {id}>
	{#each items as item (item.id)}
		<button type="button" class="btn btn-small" aria-pressed={item.id === selected} onclick={() => onselect(item.id)}>
			{item.label}
			{#if item.count !== undefined}<span>{item.count}</span>{/if}
		</button>
	{/each}
</div>

<style>
	.pills { display: flex; flex-wrap: wrap; gap: 6px; }
	button { border-radius: var(--radius-pill); padding-inline: 14px; font-weight: 500; }
	button span { color: var(--ink-muted); }
	button[aria-pressed='true'] {
		--btn-bg: var(--ink);
		--btn-border: var(--ink);
		--btn-ink: var(--surface);
		--btn-hover: var(--ink-2);
		font-weight: 600;
	}
	button[aria-pressed='true'] span { color: var(--side-ink); }
</style>
