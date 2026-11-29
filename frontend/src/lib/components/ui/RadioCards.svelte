<script lang="ts">
	const name = $props.id();
	let {
		items, selected, onselect, label, disabled = false
	}: {
		items: { id: string; label: string; note?: string; value?: string }[];
		selected: string;
		onselect: (id: string) => void;
		label: string;
		disabled?: boolean;
	} = $props();
</script>

<fieldset role="radiogroup" aria-label={label} {disabled}>
	{#each items as item (item.id)}
		<label>
			<input type="radio" {name} value={item.id} checked={item.id === selected}
				onchange={() => onselect(item.id)} data-dialog-focus={item.id === selected ? '' : undefined} />
			<span class="choice">
				<span class="mark" aria-hidden="true"></span>
				<span class="words">
					<strong>{item.label}</strong>
					{#if item.note}<span>{item.note}</span>{/if}
				</span>
				{#if item.value}<span class="value">{item.value}</span>{/if}
			</span>
		</label>
	{/each}
</fieldset>

<style>
	fieldset { display: grid; gap: 8px; min-width: 0; margin: 0; padding: 0; border: 0; }
	label { position: relative; }
	input { position: absolute; inline-size: 1px; block-size: 1px; opacity: 0; }
	.choice {
		display: flex;
		align-items: center;
		gap: 12px;
		min-height: var(--radio-card-h);
		padding: 10px 14px;
		border: 1px solid var(--line-button);
		border-radius: var(--radius-tile);
		background: var(--surface);
		cursor: pointer;
	}
	.mark { display: grid; place-items: center; flex: none; width: 18px; aspect-ratio: 1; border-radius: var(--radius-pill); border: 2px solid var(--ink-faint); }
	input:checked + .choice { border-color: var(--ink); box-shadow: inset 0 0 0 1px var(--ink); }
	input:checked + .choice .mark { border-color: var(--ink); }
	input:checked + .choice .mark::after { content: ''; width: 8px; aspect-ratio: 1; border-radius: inherit; background: var(--ink); }
	input:focus-visible + .choice { outline: var(--focus); outline-offset: 2px; }
	input:disabled + .choice { opacity: 0.65; cursor: not-allowed; }
	.words { display: grid; flex: 1; min-width: 0; overflow-wrap: anywhere; }
	.words strong, .value { font-weight: 600; }
	.words span { color: var(--ink-muted); font-size: var(--text-xs); }
	.value { font-size: var(--text-sm); font-variant-numeric: tabular-nums; text-align: right; }
</style>
