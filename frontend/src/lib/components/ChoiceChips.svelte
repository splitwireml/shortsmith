<script lang="ts">
	// A few big choice chips for one wizard screen. Picking a chip that
	// completes the answer asks the wizard to move on by itself;
	// "Something else…" never does — type, then Enter or Next.
	type Props = {
		options: string[];
		pick: 'one' | number;
		selected: string[];
		hideCustom?: boolean;
		swatches?: boolean;
		disabled?: boolean;
		onPick: (selected: string[], autoAdvance: boolean) => void;
		onConfirm: () => void;
		onCancelAuto: () => void;
	};

	let {
		options, pick, selected, hideCustom = false, swatches = false,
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

{#if pick !== 'one'}
	<p class="muted">Pick up to {pick}</p>
{/if}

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
			{#if swatches}<span class="swatch" style="background: {option.toLowerCase()}"></span>{/if}
			{option}
		</button>
	{/each}
	{#if !hideCustom}
		<button
			type="button"
			class="chip"
			class:chosen={showCustom || customValue !== ''}
			aria-pressed={showCustom || customValue !== ''}
			disabled={customDisabled}
			onclick={openCustom}>Something else…</button
		>
	{/if}
</div>

{#if atLimit && !hideCustom}
	<p class="muted small">Remove a choice to add your own words.</p>
{/if}

{#if showCustom && !hideCustom}
	<p>
		<label class="custom-label" for="something-else">Your own words</label>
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
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 0.6rem;
	}

	.chip {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		min-height: 3rem;
		padding: 0.65rem 1.1rem;
		border: 1px solid var(--line);
		border-radius: 999px;
		background: var(--paper);
		color: var(--ink);
		font: inherit;
		font-weight: 600;
		cursor: pointer;
	}

	.chip:hover {
		border-color: var(--ink-soft);
	}

	.chip:disabled {
		opacity: 0.55;
		cursor: not-allowed;
	}

	.chip.chosen {
		background: var(--primary);
		border-color: var(--primary-dark);
		color: #ffffff;
	}

	.swatch {
		width: 1.1rem;
		height: 1.1rem;
		border-radius: 50%;
		border: 1px solid rgba(0, 0, 0, 0.25);
		flex: none;
	}

	.custom-label {
		display: block;
		font-weight: 700;
		margin-bottom: 0.3rem;
	}
</style>
