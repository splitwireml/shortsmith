<script lang="ts">
	type Step = { label: string; state: 'done' | 'current' | 'stopped' | 'todo'; fill?: number; disabled?: boolean };

	let { steps, onselect, currentTone }: {
		steps: Step[]; onselect?: (index: number) => void; currentTone?: 'needs';
	} = $props();
</script>

{#snippet segment(step: Step)}
	<span class="rail" aria-hidden="true" style:--fill={`${100 * Math.min(1, Math.max(0, step.fill ?? (step.state === 'todo' ? 0 : 1)))}%`}></span>
	<span class="label" aria-hidden="true">{step.label}</span>
{/snippet}

<ol aria-label="Progress" class:needs={currentTone === 'needs'}>
	{#each steps as step, index (step.label)}
		{@const current = step.state === 'current' || step.state === 'stopped'}
		{@const clickable = onselect && !step.disabled}
		<li class={step.state} aria-current={!clickable && current ? 'step' : undefined}>
			{#if clickable}
				<button type="button" aria-current={current ? 'step' : undefined} aria-label={`${step.label} (${step.state})`} onclick={() => onselect?.(index)}>
					{@render segment(step)}
				</button>
			{:else}
				<span class="segment">
					<span class="sr-only">{step.label} ({step.state})</span>
					{@render segment(step)}
				</span>
			{/if}
		</li>
	{/each}
</ol>

<style>
	ol { display: flex; gap: 4px; padding: 0; margin: 0; list-style: none; }
	li { flex: 1 1 0; min-width: 0; }
	button, .segment {
		display: grid;
		gap: 6px;
		width: 100%;
		border: 0;
		padding: 0;
		background: transparent;
		text-align: left;
		color: var(--ink-muted);
		font-size: var(--text-xs);
	}
	button { cursor: pointer; }
	button:hover { color: var(--ink); }
	.rail { height: var(--meter-sm); border-radius: var(--radius-pill); background: var(--track-step); overflow: hidden; }
	.rail::before { content: ''; display: block; width: var(--fill); height: 100%; background: var(--ink); border-radius: inherit; }
	.current .rail::before { background: var(--busy-mark); }
	.needs .current .rail::before { background: var(--needs-strong); }
	.stopped .rail::before { background: var(--bad-ink); }
	.current .label, .stopped .label { font-weight: 700; color: var(--ink); }
	@media (width <= 860px) { button, .segment { font-size: var(--text-compact); } }
	@media (width < 420px) {
		li:not(.current, .stopped) .label { display: none; }
		button:focus-visible .label { display: block; }
		.label { width: max-content; }
		li:last-child .label { justify-self: end; }
	}
	@media (pointer: coarse) { button { min-height: var(--h-lg); } }
</style>
