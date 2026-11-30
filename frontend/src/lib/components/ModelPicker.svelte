<script lang="ts">
	// The inline model picker (docs/15-model-picker.md, "The picker"): provider
	// pills, search, sort, "Show only" chips, makers on the left and models on
	// the right, each with its price from the provider's own list. Picking a
	// priced row chooses it at once; an unpriced row confirms a price first.
	import { api } from '$lib/api';
	import { timeAgo } from '$lib/format';
	import Button from './ui/Button.svelte';
	import Icon from './ui/Icon.svelte';
	import Notice from './ui/Notice.svelte';
	import ConfirmPrice from './ConfirmPrice.svelte';
	import ModelOption from './ModelOption.svelte';
	import {
		ABILITY_LABELS,
		CONFIRM_UNITS,
		KIND_CHIPS,
		confirmEntry,
		filterRows,
		listEntry,
		makerCounts,
		sortRows,
		startChips,
		type Ability,
		type Kind,
		type ModelList,
		type ModelPrice,
		type ModelRow,
		type Slot
	} from '$lib/modelPicker';
	import { PROVIDER_LABELS, type Provider } from '$lib/providers';
	import type { KeyStatus } from '$lib/types';
	import { onMount, tick } from 'svelte';

	export interface Pick {
		provider: Provider;
		model: string;
		entry: ModelPrice;
	}

	let {
		slot,
		kind,
		title,
		providers,
		currentProvider,
		currentModel,
		keyStatus,
		onpick,
		onclose
	}: {
		slot: Slot;
		kind: Kind;
		title: string;
		providers: Provider[];
		currentProvider: Provider;
		currentModel: string;
		keyStatus: KeyStatus | null;
		onpick: (pick: Pick) => void;
		onclose: () => void;
	} = $props();

	const uid = $props.id();
	const listId = `${uid}-models`;
	// Mounted fresh for each slot, so these props are read once, on purpose.
	// svelte-ignore state_referenced_locally
	const chipsForKind = KIND_CHIPS[kind];
	// svelte-ignore state_referenced_locally
	const lockedChip: Ability | null = slot === 'reviewer' ? 'watches_video' : null;

	// svelte-ignore state_referenced_locally
	let provider = $state<Provider>(currentProvider);
	let list = $state<ModelList | null>(null);
	let loading = $state(true);
	let loadError = $state('');
	let query = $state('');
	let sort = $state<'cheapest' | 'newest' | 'name'>('cheapest');
	// The checker's chip is on from the start; load() settles the rest from the list.
	// svelte-ignore state_referenced_locally
	let chips = $state<Ability[]>(startChips(slot, []));
	let maker = $state('');
	let activeIndex = $state(0);
	let confirmingId = $state<string | null>(null);
	let exactOpen = $state(false);
	let exactId = $state('');
	let searchEl: HTMLInputElement | undefined;
	let fetchToken = 0;

	const rows = $derived(list?.models ?? []);
	const beforeMaker = $derived(filterRows(rows, { query, chips }));
	const makers = $derived(makerCounts(beforeMaker));
	// A maker the search has narrowed away falls back to All makers, so the
	// filter in force is always the one the menu shows as chosen.
	const effectiveMaker = $derived(makers.some((m) => m.maker === maker) ? maker : '');
	const visible = $derived(sortRows(filterRows(beforeMaker, { maker: effectiveMaker }), sort));
	const makerName = $derived(makers.find((m) => m.maker === effectiveMaker)?.name ?? 'All makers');
	const updatedText = $derived.by(() => {
		if (loading && !list) return 'Loading the list…';
		if (!list) return '';
		if (list.fetched_at) return `${PROVIDER_LABELS[provider]}'s list, updated ${timeAgo(list.fetched_at)}`;
		// No fallback rows were kept, so there is no built-in list to name.
		return rows.length ? `${PROVIDER_LABELS[provider]}'s built-in list` : '';
	});

	$effect(() => {
		if (activeIndex >= visible.length) activeIndex = Math.max(0, visible.length - 1);
	});

	function optionId(index: number): string {
		return `${uid}-opt-${index}`;
	}

	function notSetUp(p: Provider): boolean {
		if (!keyStatus) return false;
		if (p === 'openai_compatible') return !keyStatus.openai_compatible_base_url;
		return !keyStatus[p === 'google' ? 'gemini' : p];
	}

	async function load(refresh = false, resetFilters = false) {
		const token = ++fetchToken;
		loading = true;
		loadError = '';
		// A new provider's list replaces the old one outright: the previous
		// provider's rows must not stay clickable while this one loads.
		if (resetFilters) list = null;
		try {
			const data = await api.get<ModelList>(
				`/models?provider=${provider}&kind=${kind}${refresh ? '&refresh=1' : ''}`
			);
			if (token !== fetchToken) return;
			list = data;
			if (resetFilters) {
				chips = startChips(slot, data.models);
				maker = '';
				activeIndex = 0;
				confirmingId = null;
				exactOpen = false;
			}
		} catch (caught) {
			if (token !== fetchToken) return;
			loadError = caught instanceof Error ? caught.message : 'The model list could not be loaded.';
		} finally {
			if (token === fetchToken) loading = false;
		}
	}

	function chooseProvider(next: Provider) {
		if (next === provider) return;
		provider = next;
		void load(false, true);
	}

	function toggleChip(chip: Ability) {
		if (chip === lockedChip) return;
		chips = chips.includes(chip) ? chips.filter((c) => c !== chip) : [...chips, chip];
		activeIndex = 0;
	}

	function choose(row: ModelRow) {
		if (row.rates) {
			onpick({ provider, model: row.id, entry: listEntry(row) });
		} else {
			confirmingId = confirmingId === row.id ? null : row.id;
		}
	}

	function confirmUse(row: ModelRow, prices: number[]) {
		if (!row.confirm) return;
		onpick({ provider, model: row.id, entry: confirmEntry(row.confirm.unit, prices, row.name) });
	}

	function cancelConfirm() {
		confirmingId = null;
		searchEl?.focus();
	}

	function toggleExact(open?: boolean) {
		// The box focuses its own first field when it mounts.
		exactOpen = open ?? !exactOpen;
	}

	function cancelExact() {
		exactOpen = false;
		searchEl?.focus();
	}

	function useExact(prices: number[]) {
		const id = exactId.trim();
		if (!id) return;
		onpick({ provider, model: id, entry: confirmEntry(CONFIRM_UNITS[kind], prices, id) });
	}

	async function move(delta: number) {
		if (!visible.length) return;
		activeIndex = Math.min(visible.length - 1, Math.max(0, activeIndex + delta));
		await tick();
		document.getElementById(optionId(activeIndex))?.scrollIntoView({ block: 'nearest' });
	}

	function searchKeys(event: KeyboardEvent) {
		if (event.key === 'ArrowDown') {
			event.preventDefault();
			void move(1);
		} else if (event.key === 'ArrowUp') {
			event.preventDefault();
			void move(-1);
		} else if (event.key === 'Enter') {
			// Inside the settings form: Enter picks, never saves settings.
			event.preventDefault();
			const row = visible[activeIndex];
			if (row) choose(row);
		}
	}

	function rootKeys(event: KeyboardEvent) {
		if (event.key === 'Escape') {
			event.preventDefault();
			onclose();
		}
	}

	onMount(() => {
		void load(false, true);
		searchEl?.focus();
	});
</script>

<!-- Escape anywhere in the panel closes it (docs/15, keyboard). -->
<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<section class="picker" aria-label="Choose the model for {title}" onkeydown={rootKeys}>
	<div class="p-head">
		<div class="p-title">
			<strong>Choose the model for <span>{title}</span></strong>
			<Button size="sm" onclick={onclose}>Close</Button>
		</div>
		<div class="pills" role="radiogroup" aria-label="Provider">
			{#each providers as p (p)}
				<label class="pill" class:on={provider === p}>
					<input
						type="radio"
						name="{uid}-provider"
						value={p}
						checked={provider === p}
						onchange={() => chooseProvider(p)}
					/>
					<span>{PROVIDER_LABELS[p]}</span>
					{#if notSetUp(p)}<span class="nokey">not set up</span>{/if}
				</label>
			{/each}
		</div>
		<div class="tools">
			<div class="search">
				<Icon name="search" size={16} />
				<input
					bind:this={searchEl}
					type="text"
					role="combobox"
					aria-expanded="true"
					aria-controls={listId}
					aria-activedescendant={visible.length ? optionId(activeIndex) : undefined}
					aria-label="Search models"
					placeholder={rows.length
						? `Search ${rows.length} ${rows.length === 1 ? 'model' : 'models'} by name, maker or id`
						: 'Search models by name, maker or id'}
					bind:value={query}
					oninput={() => (activeIndex = 0)}
					onkeydown={searchKeys}
				/>
			</div>
			<select aria-label="Sort models" bind:value={sort}>
				<option value="cheapest">Cheapest first</option>
				<option value="newest">Newest first</option>
				<option value="name">Name A to Z</option>
			</select>
		</div>
		{#if chipsForKind.length}
			<div class="filters">
				<span>Show only</span>
				{#each chipsForKind as chip (chip)}
					<button
						type="button"
						class="chip"
						aria-pressed={chips.includes(chip)}
						disabled={chip === lockedChip}
						title={chip === lockedChip ? 'The checker must watch the video, so this stays on' : undefined}
						onclick={() => toggleChip(chip)}
					>
						{ABILITY_LABELS[chip]}
					</button>
				{/each}
			</div>
		{/if}
		{#if loadError}
			<div class="note">
				<Notice tone="error">
					<p>{loadError}</p>
					<Button size="sm" onclick={() => load(true)}>Try again</Button>
				</Notice>
			</div>
		{:else if list?.problem}
			<div class="note">
				<Notice tone="warn">
					<p>{list.problem}</p>
					{#if !rows.length}
						<Button size="sm" onclick={() => toggleExact(true)}>Use an exact model id</Button>
					{/if}
				</Notice>
			</div>
		{/if}
		{#if notSetUp(provider)}
			<p class="setup muted small">
				{#if provider === 'openai_compatible'}
					Add your server's address under <a href="/settings?highlight=api-keys">API keys</a> to use it.
				{:else}
					Add your {PROVIDER_LABELS[provider]} key under <a href="/settings?highlight=api-keys">API keys</a> to use these for real.
				{/if}
			</p>
		{/if}
	</div>

	<div class="p-body">
		<ul class="makers" aria-label="Makers">
			{#each makers as m (m.maker)}
				<li class:all={m.maker === ''}>
					<button
						type="button"
						aria-pressed={effectiveMaker === m.maker}
						onclick={() => {
							maker = m.maker;
							activeIndex = 0;
						}}
					>
						<span>{m.name}</span><span class="n">{m.count}</span>
					</button>
				</li>
			{/each}
		</ul>
		<div class="list">
			<select
				class="makers-select"
				aria-label="Maker"
				value={effectiveMaker}
				onchange={(event) => {
					maker = event.currentTarget.value;
					activeIndex = 0;
				}}
			>
				{#each makers as m (m.maker)}
					<option value={m.maker}>{m.name} ({m.count})</option>
				{/each}
			</select>
			<div class="l-head">
				<span><b>{makerName}</b> · {visible.length} {visible.length === 1 ? 'model' : 'models'}</span>
				<span>Price</span>
			</div>
			{#if loading && !list}
				<div aria-busy="true" aria-label="Loading models">
					{#each [0, 1, 2, 3, 4] as i (i)}<div class="skel" aria-hidden="true"></div>{/each}
				</div>
			{:else if visible.length}
				<ul class="opts" role="listbox" id={listId} aria-label="Models">
					{#each visible as row, i (row.id)}
						<ModelOption
							{row}
							{kind}
							{provider}
							inUse={provider === currentProvider && row.id === currentModel}
							active={i === activeIndex}
							optionId={optionId(i)}
							onchoose={() => choose(row)}
						/>
						{#if confirmingId === row.id && row.confirm}
							<!-- The confirm form sits under its row, outside the option:
							     an option exposes one selectable item, not form fields. -->
							<li class="confirm-row">
								<ConfirmPrice
									providerLabel={PROVIDER_LABELS[provider]}
									modelName={row.name}
									priceText={row.price_text}
									unit={row.confirm.unit}
									suggested={row.confirm.suggested}
									onuse={(prices) => confirmUse(row, prices)}
									oncancel={cancelConfirm}
								/>
							</li>
						{/if}
					{/each}
				</ul>
			{:else if query.trim()}
				<div class="empty">
					<p class="muted">No models match “{query.trim()}”</p>
					<Button size="sm" onclick={() => (query = '')}>Clear search</Button>
				</div>
			{:else}
				<div class="empty"><p class="muted">No models to show.</p></div>
			{/if}
		</div>
	</div>

	{#if exactOpen}
		<div class="exact">
			{#key provider}
				<ConfirmPrice
					providerLabel={PROVIDER_LABELS[provider]}
					modelName={exactId.trim() || 'this model'}
					priceText=""
					unit={CONFIRM_UNITS[kind]}
					suggested={provider === 'openai_compatible' ? 0 : null}
					exact
					canUseExtra={exactId.trim().length > 0}
					onuse={useExact}
					oncancel={cancelExact}
				>
					<div class="exact-id">
						<label for="{uid}-exact">Exact model id</label>
						<input
							id="{uid}-exact"
							type="text"
							placeholder="the exact name the provider expects"
							bind:value={exactId}
							onkeydown={(event) => {
								if (event.key === 'Enter') event.preventDefault();
							}}
						/>
					</div>
				</ConfirmPrice>
			{/key}
		</div>
	{/if}

	<div class="p-foot">
		<span aria-live="polite">{updatedText}</span>
		<span class="foot-links">
			<button type="button" class="linklike" onclick={() => load(true)}>Refresh list</button>
			<button type="button" class="linklike" onclick={() => toggleExact()}>
				Use an exact model id
			</button>
		</span>
	</div>
</section>

<style>
	.picker {
		border: 1px solid var(--line);
		border-radius: var(--radius-tile);
		background: var(--surface);
		overflow: hidden;
		box-shadow: 0 18px 40px -22px var(--scrim);
	}
	.p-head {
		padding: 14px 16px 12px;
		background: var(--bg);
		border-bottom: 1px solid var(--line);
	}
	.p-title {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
	}
	.p-title strong {
		font-size: var(--text-base);
		font-weight: 600;
	}
	.p-title strong span {
		font-weight: 400;
		color: var(--ink-muted);
	}
	.pills {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin-top: 10px;
	}
	.pill {
		position: relative;
		display: inline-flex;
		align-items: center;
		gap: 7px;
		min-height: var(--h-sm);
		padding: 0 14px;
		border: 1px solid var(--line-button);
		border-radius: var(--radius-pill);
		background: var(--surface);
		font-size: var(--text-sm);
		font-weight: 500;
		cursor: pointer;
	}
	.pill.on {
		background: var(--ink);
		border-color: var(--ink);
		color: var(--surface);
	}
	.pill input {
		position: absolute;
		opacity: 0;
		inline-size: 1px;
		block-size: 1px;
	}
	.pill:has(input:focus-visible) {
		outline: var(--focus);
		outline-offset: 2px;
	}
	.pill .nokey {
		font-size: var(--text-2xs);
		font-weight: 500;
		color: var(--ink-muted);
	}
	.pill.on .nokey {
		color: var(--side-ink);
	}
	.tools {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 170px;
		gap: 10px;
		margin-top: 12px;
	}
	.search {
		position: relative;
	}
	.search :global(svg) {
		position: absolute;
		left: 12px;
		top: 12px;
		color: var(--ink-muted);
		pointer-events: none;
	}
	.search input {
		max-width: none;
		padding-left: 38px;
	}
	.tools select {
		max-width: none;
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px;
		margin-top: 10px;
		font-size: var(--text-xs);
		color: var(--ink-muted);
	}
	.chip {
		display: inline-flex;
		align-items: center;
		height: 30px;
		padding: 0 11px;
		border: 1px solid var(--line-button);
		border-radius: var(--radius-pill);
		background: var(--surface);
		font-size: var(--text-xs);
		font-weight: 500;
		color: var(--ink-2);
		cursor: pointer;
	}
	.chip[aria-pressed='true'] {
		background: var(--busy-bg);
		border-color: var(--busy-mark);
		color: var(--busy-ink);
	}
	.chip:disabled {
		cursor: not-allowed;
		opacity: 0.75;
	}
	.note {
		margin-top: 12px;
	}
	.setup {
		margin: 10px 0 0;
	}
	.p-body {
		display: grid;
		grid-template-columns: 196px minmax(0, 1fr);
		height: 440px;
		max-height: 62vh;
	}
	.makers {
		margin: 0;
		padding: 8px;
		list-style: none;
		border-right: 1px solid var(--line-soft);
		overflow: auto;
	}
	.makers button {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 8px;
		width: 100%;
		min-height: 34px;
		padding: 0 10px;
		border: 0;
		border-radius: var(--radius-nav);
		background: none;
		font-size: var(--text-sm);
		color: var(--ink-2);
		text-align: left;
		cursor: pointer;
	}
	.makers button:hover {
		background: var(--bg);
	}
	.makers button[aria-pressed='true'] {
		background: var(--bg);
		color: var(--ink);
		font-weight: 600;
	}
	.makers .n {
		font-variant-numeric: tabular-nums;
		font-weight: 400;
		font-size: var(--text-xs);
		color: var(--ink-muted);
	}
	.makers .all {
		border-bottom: 1px solid var(--line-soft);
		margin-bottom: 6px;
		padding-bottom: 6px;
	}
	.makers-select {
		display: none;
	}
	.list {
		overflow: auto;
		padding: 0 8px 8px;
		min-width: 0;
	}
	.l-head {
		position: sticky;
		top: 0;
		z-index: 1;
		display: flex;
		justify-content: space-between;
		gap: 12px;
		padding: 10px 12px 6px;
		background: var(--surface);
		font-size: var(--text-xs);
		color: var(--ink-muted);
	}
	.l-head b {
		color: var(--ink);
		font-weight: 600;
	}
	.opts {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.confirm-row {
		padding: 0 2px 8px;
	}
	.confirm-row :global(.confirm) {
		margin-top: 2px;
	}
	.skel {
		height: 52px;
		margin: 6px 4px;
		border-radius: var(--radius-control);
		background: var(--track);
	}
	.empty {
		padding: 24px 12px;
		display: grid;
		gap: 10px;
		justify-items: start;
	}
	.exact {
		padding: 0 16px 12px;
		background: var(--bg);
	}
	.exact :global(.confirm) {
		margin-top: 12px;
	}
	.exact-id {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px 12px;
		margin-bottom: 10px;
	}
	.exact-id label {
		font-size: var(--text-sm);
		font-weight: 600;
	}
	.exact-id input {
		flex: 1 1 220px;
		font-family: var(--font-mono);
		font-size: var(--text-compact);
	}
	.p-foot {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		align-items: center;
		gap: 8px 16px;
		padding: 10px 16px;
		border-top: 1px solid var(--line);
		font-size: var(--text-xs);
		color: var(--ink-muted);
	}
	.foot-links {
		display: inline-flex;
		gap: 18px;
	}
	.foot-links .linklike {
		font-size: var(--text-xs);
		font-weight: 500;
	}
	@media (width < 700px) {
		.tools {
			grid-template-columns: minmax(0, 1fr);
		}
		.p-body {
			grid-template-columns: minmax(0, 1fr);
			height: auto;
			max-height: 70vh;
		}
		.makers {
			display: none;
		}
		.makers-select {
			display: block;
			margin: 10px 4px 0;
			width: calc(100% - 8px);
			max-width: none;
		}
	}
</style>
