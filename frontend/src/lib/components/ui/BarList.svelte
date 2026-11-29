<script lang="ts">
	import Money from './Money.svelte';
	import Meter from './Meter.svelte';

	type Item = { id: string; label: string; usd: number; href?: string; note?: string };

	let { items, emptyText = 'Nothing to show yet.', stacked = false }: { items: Item[]; emptyText?: string; stacked?: boolean } =
		$props();

	const max = $derived(Math.max(0, ...items.map((item) => item.usd)));
</script>

{#if items.length === 0}
	<p class="muted">{emptyText}</p>
{:else}
	<div class="stack">
		{#each items as item (item.id)}
			<div>
				<div class="bar-row" class:stacked>
					<span class="bar-label">
						{#if item.href}<a href={item.href}>{item.label}</a>{:else}{item.label}{/if}
					</span>
					<div class="bar-meter"><Meter value={item.usd} {max} label={item.label} /></div>
					<strong><Money usd={item.usd} /></strong>
				</div>
				{#if item.note}
					<p class="muted small bar-note">{item.note}</p>
				{/if}
			</div>
		{/each}
	</div>
{/if}

<style>
	.bar-row {
		display: flex;
		align-items: center;
		gap: 0.7rem;
	}

	.bar-meter { flex: 1; min-width: 2rem; }

	.bar-label {
		min-width: 0;
		overflow-wrap: anywhere;
		max-width: 16rem;
		flex: 0 1 min(35%, 12rem);
	}

	.stacked { display: grid; grid-template-columns: 1fr auto; gap: 4px 12px; font-size: var(--text-xs); }
	.stacked .bar-meter { grid-area: 2 / 1 / 3 / -1; }
	.stacked .bar-label { max-width: none; }
	.stacked strong { grid-area: 1 / 2; }

	.bar-note {
		margin: 0.2rem 0 0;
	}
</style>
