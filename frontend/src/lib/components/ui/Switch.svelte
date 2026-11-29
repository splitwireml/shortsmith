<script lang="ts">
	let {
		checked, onchange, labelledby, label, id, disabled = false, busy = false, size = 'md', dark = false
	}: {
		checked: boolean;
		onchange: (next: boolean) => void;
		labelledby?: string;
		label?: string;
		id?: string;
		disabled?: boolean;
		busy?: boolean;
		size?: 'md' | 'sm';
		dark?: boolean;
	} = $props();
</script>

<button
	type="button"
	role="switch"
	{id}
	aria-checked={checked}
	aria-labelledby={labelledby}
	aria-label={label}
	aria-disabled={busy || undefined}
	{disabled}
	class={['switch', size, { dark }]}
	onclick={() => { if (!busy) onchange(!checked); }}
>
	<span class="track" aria-hidden="true"><span class="knob"></span></span>
</button>

<style>
	.switch {
		--width: var(--switch-md-w);
		--height: var(--switch-md-h);
		--off-border: var(--ink-faint);
		--off-bg: var(--surface);
		--off-knob: var(--ink-faint);
		--on-bg: var(--ink);
		--on-knob: var(--surface);
		display: inline-grid;
		place-items: center;
		flex: none;
		padding: 0;
		border: 0;
		border-radius: var(--radius-pill);
		background: transparent;
		cursor: pointer;
	}
	.sm { --width: var(--switch-sm-w); --height: var(--switch-sm-h); }
	.dark {
		--off-border: var(--side-control);
		--off-bg: var(--side-switch-off);
		--off-knob: var(--side-muted);
		--on-bg: var(--needs-side-bg);
		--on-knob: var(--side-bg);
	}
	.track {
		display: flex;
		align-items: center;
		width: var(--width);
		height: var(--height);
		padding: 2px;
		border: 1px solid var(--off-border);
		border-radius: var(--radius-pill);
		background: var(--off-bg);
	}
	.knob { width: calc(var(--height) - 6px); aspect-ratio: 1; border-radius: var(--radius-pill); background: var(--off-knob); }
	[aria-checked='true'] .track { justify-content: flex-end; border-color: var(--on-bg); background: var(--on-bg); }
	[aria-checked='true'] .knob { background: var(--on-knob); }
	.switch:is(:disabled, [aria-disabled='true']) { opacity: 0.55; cursor: not-allowed; }
	@media (pointer: coarse) {
		.switch { min-width: var(--h-lg); min-height: var(--h-lg); }
	}
</style>
