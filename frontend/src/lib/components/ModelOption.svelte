<script lang="ts">
	// One model in the picker's list (docs/15): name with its ability tags,
	// the id, context and month under it, the price on the right. The picker
	// renders any confirm box under this row, outside the option itself.
	import Badge from './ui/Badge.svelte';
	import { plainDate } from '$lib/format';
	import { ABILITY_LABELS, priceWords, type Kind, type ModelRow } from '$lib/modelPicker';
	import type { Provider } from '$lib/providers';

	let {
		row,
		kind,
		provider,
		inUse,
		active,
		optionId,
		onchoose
	}: {
		row: ModelRow;
		kind: Kind;
		provider: Provider;
		inUse: boolean;
		active: boolean;
		optionId: string;
		onchoose: () => void;
	} = $props();

	const price = $derived(priceWords(row, kind, provider));
	const context = $derived.by(() => {
		if (!row.context) return '';
		if (row.context >= 1_000_000) return `${Number((row.context / 1_000_000).toFixed(1))}M context`;
		return `${Math.round(row.context / 1000)}K context`;
	});
	const month = $derived(
		row.created
			? new Date(row.created * 1000).toLocaleDateString('en-GB', {
					month: 'short',
					year: 'numeric',
					timeZone: 'UTC'
				})
			: ''
	);
</script>

<li role="option" id={optionId} aria-selected={active} class:cursor={active}>
	<button type="button" tabindex="-1" class="opt" onclick={onchoose}>
		<span class="name">
			{row.name}
			{#if inUse}<Badge tone="ok" mark="none">In use</Badge>{/if}
			{#each row.abilities as ability (ability)}
				<span class="tag">{ABILITY_LABELS[ability]}</span>
			{/each}
		</span>
		<span class="meta">
			<span class="id">{row.id}</span>
			{#if context}<span>· {context}</span>{/if}
			{#if month}<span>· {month}</span>{/if}
		</span>
		<span class="price">
			{price.amount}
			{#if price.unit}<small>{price.unit}</small>{/if}
		</span>
	</button>
	{#if row.shuts_down}<p class="flag">Shuts down {plainDate(row.shuts_down)}</p>{/if}
	{#if row.note}<p class="flag">{row.note}</p>{/if}
</li>

<style>
	li {
		padding: 2px;
		border-radius: var(--radius-control);
	}
	li.cursor {
		background: var(--busy-bg);
	}
	.opt {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		column-gap: 16px;
		row-gap: 2px;
		width: 100%;
		padding: 8px 10px;
		border: 0;
		border-radius: var(--radius-control);
		background: none;
		text-align: left;
		cursor: pointer;
	}
	.opt:hover {
		background: var(--bg);
	}
	li.cursor .opt:hover {
		background: transparent;
	}
	.name {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 8px;
		font-weight: 600;
		font-size: var(--text-sm);
		line-height: 1.35;
		min-width: 0;
	}
	.tag {
		padding: 3px 8px;
		border-radius: var(--radius-pill);
		background: var(--neutral-bg);
		color: var(--neutral-ink);
		font-size: var(--text-2xs);
		font-weight: 500;
	}
	.meta {
		grid-column: 1 / 2;
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		font-size: var(--text-xs);
		color: var(--ink-muted);
		min-width: 0;
	}
	.id {
		font-family: var(--font-mono);
		font-size: var(--text-2xs);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.price {
		grid-column: 2;
		grid-row: 1 / 3;
		align-self: center;
		text-align: right;
		font-variant-numeric: tabular-nums;
		font-size: var(--text-sm);
		font-weight: 600;
		line-height: 1.3;
		white-space: nowrap;
	}
	.price small {
		display: block;
		font-weight: 400;
		font-size: var(--text-2xs);
		color: var(--ink-muted);
	}
	.flag {
		margin: 2px 10px 6px;
		font-size: var(--text-xs);
		color: var(--ink-muted);
	}
	@media (width < 700px) {
		.opt {
			grid-template-columns: minmax(0, 1fr);
		}
		.price {
			grid-column: 1;
			grid-row: auto;
			text-align: left;
			white-space: normal;
		}
		.price small {
			display: inline;
			margin-left: 6px;
		}
	}
</style>
