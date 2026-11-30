<script lang="ts">
	// The box that settles a price Shortsmith cannot read as one number
	// (docs/15, mockup settings--ai-models--price): the provider's own words,
	// a figure to plan budgets with, starting at the highest suggested.
	import Button from './ui/Button.svelte';
	import InputAffix from './ui/InputAffix.svelte';
	import type { ConfirmUnit } from '$lib/modelPicker';
	import { onMount, type Snippet } from 'svelte';

	let {
		providerLabel,
		modelName,
		priceText,
		unit,
		suggested,
		exact = false,
		canUseExtra = true,
		onuse,
		oncancel,
		children
	}: {
		providerLabel: string;
		modelName: string;
		priceText: string;
		unit: ConfirmUnit;
		suggested: number | null;
		exact?: boolean;
		canUseExtra?: boolean;
		onuse: (prices: number[]) => void;
		oncancel: () => void;
		children?: Snippet;
	} = $props();

	const uid = $props.id();
	// Mounted fresh for each row, so these props are read once, on purpose.
	// svelte-ignore state_referenced_locally
	const two = unit === 'per_1m_tokens';
	// svelte-ignore state_referenced_locally
	const start = suggested === null ? '' : String(suggested);
	let first = $state(start);
	let second = $state(start);

	const words: Record<ConfirmUnit, string> = {
		per_1m_tokens: 'per 1M tokens',
		per_image: 'per picture',
		per_second: 'per second',
		per_minute: 'per minute of speech'
	};
	const fields: Record<ConfirmUnit, { first: string; second?: string; suffix: string }> = {
		per_1m_tokens: { first: 'Price in', second: 'Price out', suffix: 'per 1M tokens' },
		per_image: { first: 'Price per picture', suffix: 'a picture' },
		per_second: { first: 'Price per second', suffix: 'a second' },
		per_minute: { first: 'Price per minute', suffix: 'a minute' }
	};

	function parse(value: string | number): number | null {
		// A number input hands its binding back as a number, not text.
		const text = String(value ?? '').trim();
		if (text === '') return null;
		const n = Number(text);
		return Number.isFinite(n) && n >= 0 ? n : null;
	}

	const prices = $derived.by(() => {
		const a = parse(first);
		if (a === null) return null;
		if (!two) return [a];
		const b = parse(second);
		return b === null ? null : [a, b];
	});
	const canUse = $derived(prices !== null && canUseExtra);

	function use() {
		if (prices) onuse(prices);
	}

	function keys(event: KeyboardEvent) {
		// Inside the settings form: Enter uses the model, never saves settings.
		if (event.key === 'Enter') {
			event.preventDefault();
			if (canUse) use();
		}
	}

	// Opening the box puts the keyboard in its first field (an exact-id
	// field first when one is shown, else the first price).
	let box: HTMLDivElement | undefined;
	onMount(() => box?.querySelector('input')?.focus());
</script>

<div class="confirm" bind:this={box}>
	{#if exact}
		<p>Shortsmith plans budgets with the price you choose here. Money spent still records what each call really cost.</p>
	{:else if priceText}
		<p>
			{providerLabel} lists this model at <q>{priceText}</q>. Shortsmith can't read one number from
			that, so choose the price {words[unit]} to plan budgets with.
			{#if suggested !== null}It starts at the highest figure so a budget is never short. {/if}
			Money spent still records what each call really cost.
		</p>
	{:else}
		<p>
			{providerLabel} does not list a price for this model, so choose the price {words[unit]} to
			plan budgets with. Money spent still records what each call really cost.
		</p>
	{/if}
	{@render children?.()}
	<div class="c-row">
		<label for="{uid}-first">{fields[unit].first}</label>
		<InputAffix
			id="{uid}-first"
			prefix="$"
			suffix={fields[unit].suffix}
			type="number"
			min="0"
			step="any"
			inputmode="decimal"
			bind:value={first}
			onkeydown={keys}
		/>
		{#if two}
			<label for="{uid}-second">{fields[unit].second}</label>
			<InputAffix
				id="{uid}-second"
				prefix="$"
				suffix={fields[unit].suffix}
				type="number"
				min="0"
				step="any"
				inputmode="decimal"
				bind:value={second}
				onkeydown={keys}
			/>
		{/if}
		<Button variant="primary" size="sm" disabled={!canUse} onclick={use}>Use {modelName}</Button>
		<Button size="sm" onclick={oncancel}>Cancel</Button>
	</div>
</div>

<style>
	.confirm {
		margin-top: 10px;
		padding: 14px;
		border: 1px solid var(--busy-mark);
		border-radius: var(--radius-tile);
		background: var(--surface);
	}
	.confirm p {
		margin: 0 0 10px;
		font-size: var(--text-sm);
		color: var(--ink-2);
		max-width: 66ch;
	}
	.confirm q {
		font-family: var(--font-mono);
		font-size: var(--text-xs);
		quotes: none;
		background: var(--bg);
		padding: 2px 6px;
		border-radius: var(--radius-nav);
	}
	.c-row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px 12px;
	}
	.c-row label {
		font-size: var(--text-sm);
		font-weight: 600;
	}
	.c-row :global(.affix) {
		max-width: 13rem;
	}
	.c-row :global(input) {
		font-variant-numeric: tabular-nums;
	}
</style>
