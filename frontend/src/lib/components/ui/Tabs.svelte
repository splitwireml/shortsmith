<script lang="ts">
	import type { Snippet } from 'svelte';

	const uid = $props.id();
	let {
		items, selected, onselect, label = 'Sections', id = uid, children
	}: {
		items: { id: string; label: string }[];
		selected: string;
		onselect: (id: string) => void;
		label?: string;
		id?: string;
		children?: Snippet<[string]>;
	} = $props();

	const active = $derived(items.find((item) => item.id === selected) ?? items[0]);
	const activeId = $derived(active?.id);
	let strip: HTMLDivElement;

	$effect(() => {
		const tab = activeId && document.getElementById(`${id}-tab-${activeId}`);
		if (!tab || !strip) return;
		const bounds = strip.getBoundingClientRect();
		const target = tab.getBoundingClientRect();
		if (target.left < bounds.left) strip.scrollLeft += target.left - bounds.left;
		else if (target.right > bounds.right) strip.scrollLeft += target.right - bounds.right;
	});

	function move(event: KeyboardEvent, index: number) {
		const last = items.length - 1;
		let next: number;
		switch (event.key) {
			case 'ArrowLeft': next = index === 0 ? last : index - 1; break;
			case 'ArrowRight': next = index === last ? 0 : index + 1; break;
			case 'Home': next = 0; break;
			case 'End': next = last; break;
			default: return;
		}
		event.preventDefault();
		const item = items[next];
		document.getElementById(`${id}-tab-${item.id}`)?.focus({ preventScroll: true });
		onselect(item.id);
	}
</script>

<div bind:this={strip} class="tabs" role="tablist" aria-label={label}>
	{#each items as item, index (item.id)}
		<button
			type="button"
			role="tab"
			id={`${id}-tab-${item.id}`}
			aria-controls={item.id === active?.id ? `${id}-panel-${item.id}` : undefined}
			aria-selected={item.id === active?.id}
			tabindex={item.id === active?.id ? 0 : -1}
			onclick={() => onselect(item.id)}
			onkeydown={(event) => move(event, index)}
		>{item.label}</button>
	{/each}
</div>
{#if children && active}
	<div role="tabpanel" id={`${id}-panel-${active.id}`} aria-labelledby={`${id}-tab-${active.id}`} tabindex="0">
		{@render children(active.id)}
	</div>
{/if}

<style>
	.tabs { display: flex; gap: 4px; overflow-x: auto; border-bottom: 1px solid var(--line); }
	button {
		flex: 0 0 auto;
		min-height: var(--h-lg);
		padding: 0 14px;
		border: 0;
		border-bottom: 2px solid transparent;
		background: transparent;
		font-size: var(--text-sm);
		font-weight: 600;
		color: var(--ink-muted);
		cursor: pointer;
	}
	button[aria-selected='true'] { color: var(--ink); border-bottom-color: currentColor; }
	button:hover { color: var(--ink); }
	button:focus-visible { outline-offset: -3px; }
</style>
