<script lang="ts">
	// A few big choice chips for one wizard screen. Picking a chip that
	// completes the answer asks the wizard to move on by itself;
	// "Something else…" never does — type, then Enter or Next.
	import Icon from './ui/Icon.svelte';

	type Props = {
		options: string[];
		pick: 'one' | number;
		optional?: boolean;
		selected: string[];
		hideCustom?: boolean;
		swatches?: boolean;
		disabled?: boolean;
		onPick: (selected: string[], autoAdvance: boolean) => void;
		onConfirm: () => void;
		onCancelAuto: () => void;
	};

	let {
		options, pick, selected, optional = false, hideCustom = false, swatches = false,
		disabled = false, onPick, onConfirm, onCancelAuto
	}: Props = $props();

	const max = $derived(pick === 'one' ? 1 : pick);
	// The typed answer, if any: the one selection that is not a chip label.
	const customValue = $derived(selected.find((value) => !options.includes(value)) ?? '');
	// At the pick limit a new typed answer cannot be added either;
	// one already typed stays editable.
	const atLimit = $derived(pick !== 'one' && selected.length >= max && customValue === '');
	const customDisabled = $derived(disabled || atLimit);

	// Mounted afresh per screen (keyed by the wizard), so this can start from props.
	// svelte-ignore state_referenced_locally
	let customText = $state(selected.find((value) => !options.includes(value)) ?? '');
	// svelte-ignore state_referenced_locally
	let showCustom = $state(customText !== '');
	let customInput = $state<HTMLInputElement | null>(null);

	function tapOption(option: string) {
		if (disabled) return;
		if (pick === 'one') {
			if (selected.includes(option)) {
				// A second tap on the same chip just stops the move-on timer.
				onCancelAuto();
				return;
			}
			customText = '';
			showCustom = false;
			onPick([option], true);
			return;
		}
		if (selected.includes(option)) {
			onPick(selected.filter((value) => value !== option), false);
		} else if (selected.length < max) {
			const next = [...selected, option];
			onPick(next, next.length === max);
		}
	}

	function openCustom() {
		if (customDisabled) return;
		onCancelAuto();
		showCustom = true;
		setTimeout(() => customInput?.focus());
	}

	function typeCustom(event: Event) {
		customText = (event.currentTarget as HTMLInputElement).value;
		onCancelAuto();
		const typed = customText.trim();
		const withoutCustom = selected.filter((value) => options.includes(value));
		if (!typed) {
			// Clearing the box takes the typed answer away again.
			if (customValue) onPick(withoutCustom, false);
			return;
		}
		if (pick === 'one') onPick([typed], false);
		else if (customValue) onPick([...withoutCustom, typed], false);
		else if (withoutCustom.length < max) onPick([...withoutCustom, typed], false);
	}

	function customKey(event: KeyboardEvent) {
		if (event.key === 'Enter') {
			event.preventDefault();
			onConfirm();
		}
	}
</script>

<p class="muted">{pick === 'one' ? 'Pick one.' : `Pick up to ${pick}.`}
	{#if optional}You may skip this.{/if}
	<strong>{selected.length} picked</strong>
</p>

<div class="chips">
	{#each options as option (option)}
		<button
			type="button"
			class="chip"
			class:chosen={selected.includes(option)}
			aria-pressed={selected.includes(option)}
			disabled={disabled || (pick !== 'one' && !selected.includes(option) && selected.length >= max)}
			onclick={() => tapOption(option)}
		>
			{#if swatches}<span class="swatch" style:--swatch={option.toLowerCase()}></span>{/if}
			{#if selected.includes(option)}<Icon name="check" size={14} weight={2.5} />{/if}
			{option}
		</button>
	{/each}
</div>

{#if !hideCustom && !showCustom}
	<button type="button" class="linklike custom" disabled={customDisabled} onclick={openCustom}>Something else…</button>
{/if}


{#if atLimit && !hideCustom}
	<p class="muted small">Remove a choice to add your own words.</p>
{/if}

{#if showCustom && !hideCustom}
	<p>
		<label class="custom-label" for="something-else">Or say it in your own words</label>
		<input
			id="something-else"
			bind:this={customInput}
			value={customText}
			{disabled}
			placeholder="Type here, then press Enter or Next"
			oninput={typeCustom}
			onkeydown={customKey}
		/>
	</p>
{/if}

<style>
	p { margin: 0; }
	strong { color: var(--ink); }
	.chips { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr)); gap: 10px; }
	.chip {
		display: inline-flex; align-items: center; justify-content: center; gap: 6px;
		min-height: calc(var(--h-lg) + 8px); padding: 8px 12px;
		border: 1px solid var(--line-button); border-radius: var(--radius-tile);
		background: var(--surface); color: var(--ink); font-size: var(--text-sm); font-weight: 600; cursor: pointer;
	}
	.chip:hover:not(:disabled) { border-color: var(--ink-muted); }
	.chip:disabled { opacity: .55; cursor: not-allowed; }
	.chip.chosen { background: var(--ink); border-color: var(--ink); color: var(--surface); }
	.swatch { width: 1rem; aspect-ratio: 1; border-radius: var(--radius-pill); border: 1px solid var(--line-control); background: var(--swatch); flex: none; }
	.custom { align-self: flex-start; padding-inline: 0; }
	.custom-label { display: block; font-weight: 600; margin-bottom: 4px; }
</style>
