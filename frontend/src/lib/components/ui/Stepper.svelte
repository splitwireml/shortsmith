<script lang="ts">
	import Icon from './Icon.svelte';

	let {
		steps, direction = 'row', onselect
	}: {
		steps: { id: string; label: string; note: string; state: 'done' | 'current' | 'todo' }[];
		direction?: 'row' | 'column';
		onselect: (id: string) => void;
	} = $props();
</script>

<ol class={direction}>
	{#each steps as step, index (step.id)}
		<li>
			<button type="button" class={step.state} aria-current={step.state === 'current' ? 'step' : undefined} onclick={() => onselect(step.id)}>
				<span class="number" aria-hidden="true">
					{#if step.state === 'done'}<Icon name="check" size={12} weight={3} />{:else}{index + 1}{/if}
				</span>
				<span class="copy"><strong>{step.label}</strong><span>{step.note}</span></span>
			</button>
		</li>
	{/each}
</ol>

<style>
	ol { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
	.row { grid-template-columns: repeat(auto-fit, minmax(min(100%, 130px), 1fr)); }
	.column { gap: 4px; }
	button {
		display: flex;
		align-items: center;
		gap: 12px;
		width: 100%;
		min-height: var(--step-card-h);
		padding: 8px 12px;
		border: 1px solid var(--line);
		border-radius: var(--radius-tile);
		background: var(--surface);
		font-size: var(--text-sm);
		text-align: left;
		cursor: pointer;
	}
	.column button:not(.current) { background: transparent; border-color: transparent; }
	button:hover, .column button:hover { border-color: var(--ink-muted); }
	button.current { border-color: var(--ink); }
	.copy { display: grid; min-width: 0; }
	.copy span { font-size: var(--text-xs); color: var(--ink-muted); }
	.number {
		display: grid;
		place-items: center;
		flex: none;
		width: var(--step-mark);
		aspect-ratio: 1;
		border: 1px solid var(--ink-faint);
		border-radius: var(--radius-pill);
		font-size: var(--text-xs);
		font-weight: 700;
		color: var(--ink-muted);
	}
	.current .number { border-color: var(--ink); color: var(--ink); }
	.done .number { border-color: var(--ink); background: var(--ink); color: var(--surface); }
	@media (width <= 860px) { .row { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
	@media (width < 420px) { .row { grid-template-columns: minmax(0, 1fr); } }
</style>
