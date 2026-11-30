<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { refreshShell } from '$lib/shell.svelte';
	import { api } from '$lib/api';
	import ApiKeys from '$lib/components/ApiKeys.svelte';
	import AppUpdates from '$lib/components/AppUpdates.svelte';
	import Badge from '$lib/components/ui/Badge.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Icon from '$lib/components/ui/Icon.svelte';
	import InputAffix from '$lib/components/ui/InputAffix.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import SettingRow from '$lib/components/ui/SettingRow.svelte';
	import Tabs from '$lib/components/ui/Tabs.svelte';
	import Switch from '$lib/components/ui/Switch.svelte';
	import ModelPicker, { type Pick } from '$lib/components/ModelPicker.svelte';
	import {
		PROVIDER_LABELS,
		agentProviderChoices,
		charactersAllowed,
		providerChoices,
		serverSetsEffort,
		type Provider
	} from '$lib/providers';
	import { SLOT_KINDS, priceWords, type ModelPrice, type Slot } from '$lib/modelPicker';
	import YoutubeConnect from '$lib/components/YoutubeConnect.svelte';
	import { practiceState, readPracticeSettings, setPractice } from '$lib/practice.svelte';
	import { invalidSetting, numberSettings, settingsTabs, tabForHighlight, wordingRows } from '$lib/settingsTabs';
	import { pickTab } from '$lib/videoTabs';
	import type { KeyStatus, Settings } from '$lib/types';
	import { onMount, tick } from 'svelte';

	const efforts = ['low', 'medium', 'high', 'xhigh'];
	const mediaRows = [
		{ slot: 'video', label: 'Clips', hint: 'Length and size are set on each recipe.' },
		{ slot: 'image', label: 'Pictures', hint: 'Thumbnails and start and end pictures.' },
		{ slot: 'voice', label: 'Voices', hint: "The narrator and characters' lines." }
	] as const;
	const tab = $derived(pickTab(settingsTabs, page.url.searchParams.get('tab')
		?? tabForHighlight(page.url.searchParams.get('highlight') ?? '')));

	function select(id: string) {
		const url = new URL(page.url);
		url.searchParams.set('tab', id);
		url.searchParams.delete('highlight');
		return goto(url, { replaceState: true, noScroll: true, keepFocus: true });
	}

	let form = $state<Settings | null>(null);
	let keys = $state({ gemini: '', openrouter: '', sunra: '', openai: '', openai_compatible: '' });
	let address = $state<string | null>(null);
	let practiceDraft = $state<boolean | null>(null);
	const practiceChecked = $derived(practiceDraft ?? practiceState.on);
	let loading = $state(true);
	let loadError = $state('');
	let saving = $state(false);
	let saveError = $state('');
	let notice = $state('');
	// The AI models tab: which picker is open (one at a time), whether each
	// provider is set up, and the price entry for every pick since the last save.
	let keyStatus = $state<KeyStatus | null>(null);
	let openSlot = $state<Slot | null>(null);
	let pickedPrices = $state<Record<string, ModelPrice>>({});

	function providerOf(slot: Slot): Provider {
		return (form?.[`${slot}_provider`] ?? 'google') as Provider;
	}

	function chosenFor(slot: Slot) {
		return (
			form?.chosen?.[slot] ?? { name: form?.[`${slot}_model`] ?? '', price_text: '', rates: null }
		);
	}

	// The closed row's price in two parts (decision 29): priceWords on the
	// chosen rates where there are any, else the server's price text as it is.
	function priceFor(slot: Slot): { amount: string; unit: string } {
		const chosen = chosenFor(slot);
		if (!chosen.rates) return { amount: chosen.price_text, unit: '' };
		return priceWords(chosen, SLOT_KINDS[slot], providerOf(slot));
	}

	function toggle(slot: Slot) {
		openSlot = openSlot === slot ? null : slot;
	}

	async function closePicker(refocus = false) {
		const slot = openSlot;
		openSlot = null;
		if (refocus && slot) {
			await tick();
			document.getElementById(`input-${slot}-model`)?.focus();
		}
	}

	function pick(slot: Slot, chosen: Pick) {
		if (!form) return;
		form[`${slot}_provider`] = chosen.provider;
		form[`${slot}_model`] = chosen.model;
		pickedPrices[chosen.model] = chosen.entry;
		form.chosen = {
			...form.chosen,
			[slot]: { name: chosen.entry.name, price_text: chosen.entry.price_text, rates: chosen.entry.rates }
		};
		// A ready-made default narrator name follows the voice provider, as the
		// old provider select did; a name typed by hand is left alone.
		if (slot === 'voice' && ['Kore', 'alloy'].includes(form.narrator_voice)) {
			form.narrator_voice =
				chosen.provider === 'openai' || chosen.provider === 'openai_compatible' ? 'alloy' : 'Kore';
		}
		void closePicker(true);
	}

	async function load() {
		loading = true;
		try {
			form = await readPracticeSettings();
			loadError = '';
		} catch (caught) {
			loadError =
				caught instanceof Error ? caught.message : 'Settings could not be loaded. Try again.';
		} finally {
			loading = false;
		}
		keyStatus = await api.get<KeyStatus>('/settings/keys').catch(() => null);
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (!form || saving) return;
		saveError = notice = '';
		const invalid = invalidSetting(form);
		if (invalid) {
			saveError = invalid.message;
			await select(invalid.tab);
			await tick();
			document.getElementById(invalid.id)?.focus();
			return;
		}
		saving = true;
		try {
			form = await api.put<Settings>('/settings', {
				monthly_budget_usd: form.monthly_budget_usd,
				per_video_cap_usd: form.per_video_cap_usd,
				retention_days: form.retention_days,
				max_storage_gb: form.max_storage_gb,
				...(practiceDraft !== null ? { practice_mode: practiceDraft } : {}),
				planner_provider: form.planner_provider,
				reviewer_provider: form.reviewer_provider,
				analyst_provider: form.analyst_provider,
				helper_provider: form.helper_provider,
				planner_model: form.planner_model,
				planner_effort: form.planner_effort,
				reviewer_model: form.reviewer_model,
				reviewer_effort: form.reviewer_effort,
				analyst_model: form.analyst_model,
				analyst_effort: form.analyst_effort,
				helper_model: form.helper_model,
				helper_effort: form.helper_effort,
				video_model: form.video_model,
				image_model: form.image_model,
				voice_model: form.voice_model,
				video_provider: form.video_provider,
				image_provider: form.image_provider,
				voice_provider: form.voice_provider,
				narrator_voice: form.narrator_voice,
				// The price for every model picked since the last save (docs/15).
				...(Object.keys(pickedPrices).length ? { model_prices: pickedPrices } : {})
			});
			pickedPrices = {};
			setPractice(form.practice_mode);
			practiceDraft = null;
			void refreshShell();
			notice = 'Your settings have been saved.';
		} catch (caught) {
			saveError =
				caught instanceof Error ? caught.message : 'Settings could not be saved. Try again.';
		} finally {
			saving = false;
		}
	}

	onMount(load);
</script>

{#snippet pickButton(slot: Slot, label: string)}
	{@const chosen = chosenFor(slot)}
	{@const price = priceFor(slot)}
	<button
		type="button"
		class="pick"
		id="input-{slot}-model"
		aria-expanded={openSlot === slot}
		aria-controls="picker-{slot}"
		aria-label="{label} model: {chosen.name} from {PROVIDER_LABELS[providerOf(slot)]}. Change"
		onclick={() => toggle(slot)}
	>
		<Badge tone="neutral" mark="none">{PROVIDER_LABELS[providerOf(slot)]}</Badge>
		<span class="who">
			<span class="name">{chosen.name}</span>
			<span class="id">{form?.[`${slot}_model`]}</span>
		</span>
		<span class="price">
			{price.amount}
			{#if price.unit}<small>{price.unit}</small>{/if}
		</span>
		<Icon name="chevron-right" size={16} weight={1.9} />
	</button>
{/snippet}

{#snippet picker(slot: Slot, label: string, providers: Provider[])}
	{#if openSlot === slot}
		<div class="picker-slot" id="picker-{slot}">
			<ModelPicker
				{slot}
				kind={SLOT_KINDS[slot]}
				title={label}
				{providers}
				currentProvider={providerOf(slot)}
				currentModel={form?.[`${slot}_model`] ?? ''}
				{keyStatus}
				onpick={(chosen) => pick(slot, chosen)}
				onclose={() => closePicker(true)}
			/>
		</div>
	{/if}
{/snippet}

<div class="container container-form settings">
	<PageHeader title="Settings" lede="Money limits, practice mode, API keys and your YouTube connection." />
	<Tabs id="settings" label="Settings" items={settingsTabs} selected={tab} onselect={select}>
		{#snippet children(active)}
			{#if notice}<div class="message"><Notice tone="ok">{notice}</Notice></div>{/if}
			{#if saveError}<div class="message"><Notice tone="error">{saveError}</Notice></div>{/if}
			{#if active === 'youtube'}
				<section class="card" id="youtube">
					<h2>Your YouTube channel</h2>
					<YoutubeConnect showDisconnect />
					<p class="muted small connection-note">While your Google consent screen is in “Testing”, Google ends the sign-in after 7 days and you connect again here. Nothing is lost when that happens.</p>
				</section>
			{:else if active === 'api-keys'}
				<ApiKeys bind:keys bind:address onstatus={(fresh) => (keyStatus = fresh)} />
			{:else if active === 'app-updates'}
				<AppUpdates />
			{:else if form}
				<form class="card" onsubmit={save}>
					<fieldset disabled={saving}>
						{#if active === 'advanced'}
							<section id="advanced-settings">
								<h2>AI models</h2>
								<p class="muted small intro">Choose who makes each part of a video and which model they use. Each price comes from the provider's own list. Money spent records what every call really cost.</p>
								<div class="group" id="media-choices">
									<h3>Making the video</h3>
									{#each mediaRows as { slot, label, hint } (slot)}
										<div class="rowline media">
											<div class="words"><b>{label}</b><span>{hint}</span></div>
											{@render pickButton(slot, label)}
											{@render picker(slot, label, providerChoices(slot))}
										</div>
									{/each}
									{#if form.voice_provider !== 'google'}
										<SettingRow label="Narrator voice" inputId="input-narrator-voice"
											hint="The ready-made voice that speaks every narrated line while voices come from another provider. OpenAI and your own server use names like alloy; OpenRouter and Sunra take Google's names, such as Kore.">
											<input id="input-narrator-voice" bind:value={form.narrator_voice} required />
										</SettingRow>
									{/if}
									{#if !charactersAllowed(form)}
										<div class="group-note">
											<Notice tone="warn">Characters and settings only work when clips, pictures and voices all come from Google.</Notice>
										</div>
									{/if}
								</div>
								<div class="group">
									<h3>Writing and checking, and how hard each one thinks</h3>
									{#each wordingRows as { role, label, hint } (role)}
										<div class="rowline">
											<div class="words"><b>{label}</b><span>{hint}</span></div>
											{@render pickButton(role, label)}
											{#if serverSetsEffort(form[`${role}_provider`])}
												<span class="effort-set">Effort: set by the server</span>
											{:else}
												<select class="effort" aria-label="{label} effort" bind:value={form[`${role}_effort`]}>
													{#each efforts as effort (effort)}
														<option value={effort}>Effort: {effort === 'xhigh' ? 'extra high' : effort}</option>
													{/each}
												</select>
											{/if}
											{@render picker(role, label, agentProviderChoices(role))}
											{#if role === 'reviewer' && form.reviewer_provider === 'openrouter'}
												<p class="muted small video-note">This step sends the whole video to OpenRouter. Pick a model that can watch video.</p>
											{/if}
										</div>
									{/each}
								</div>
							</section>
						{:else}
							<h2>{active === 'money' ? 'Money and practice' : 'Storage'}</h2>
							{#each numberSettings.filter((row) => row.tab === active) as row (row.id)}
								<SettingRow label={row.label} hint={row.hint} id="setting-{row.id}" inputId="input-{row.id}">
									<InputAffix id="input-{row.id}" type="number" min={row.min} step={row.step} required
										prefix={'prefix' in row ? row.prefix : undefined} suffix={'suffix' in row ? row.suffix : undefined}
										bind:value={form[row.name]} />
								</SettingRow>
							{/each}
							{#if active === 'money'}
								<SettingRow label="Practice mode" id="setting-practice-mode" inputId="input-practice-mode"
									hint="Clips are free coloured test clips and nothing is uploaded to YouTube. Writing the plan still costs a few cents. The menu on the left shows “Practice mode is on” in yellow. On a small screen, open Menu to see it.">
									<div class="row small">
										<Switch id="input-practice-mode" label="Practice mode" checked={practiceChecked}
											disabled={saving} onchange={(next) => (practiceDraft = next)} />
										<span>{practiceChecked ? 'On' : 'Off — real videos'}</span>
									</div>
								</SettingRow>
							{/if}
						{/if}
						<footer><Button type="submit" variant="primary" size="lg" disabled={saving}>{saving ? 'Saving…' : 'Save settings'}</Button></footer>
					</fieldset>
				</form>
			{:else if loading}<p class="muted">Loading…</p>
			{:else if loadError}<Notice tone="error"><p>{loadError}</p><Button size="sm" onclick={load}>Try again</Button></Notice>{/if}
		{/snippet}
	</Tabs>
	<p class="muted small reopen"><a href="/setup">Reopen the setup guide</a></p>
</div>

<style>
	.settings { display: grid; gap: 18px; }
	.card { padding: 22px 24px; }
	fieldset { margin: 0; padding: 0; border: 0; min-inline-size: 0; }
	h2 { margin: 0 0 14px; }
	.connection-note { margin: 14px 0 0; }
	.reopen a { color: inherit; }
	.message { margin-bottom: var(--gap-cards); }
	footer { border-top: 1px solid var(--line-soft); padding-top: 16px; }

	/* The AI models tab (mockup settings--ai-models): two groups of closed
	   rows, each opening its picker inline underneath. */
	.intro { margin: 0; max-width: 72ch; }
	.group { border-top: 1px solid var(--line-soft); margin-top: 16px; padding-top: 12px; }
	.group h3 {
		margin: 0 0 2px;
		font-family: var(--font-text);
		font-size: var(--text-xs);
		font-weight: 600;
		color: var(--ink-muted);
	}
	.rowline {
		display: grid;
		grid-template-columns: 200px minmax(0, 1fr) 150px;
		column-gap: 14px;
		align-items: center;
		padding: 7px 0;
	}
	.rowline.media .pick { grid-column: 2 / 4; }
	.words b { display: block; font-weight: 600; font-size: var(--text-sm); }
	.words span { display: block; font-size: var(--text-xs); line-height: 1.4; color: var(--ink-muted); }
	.pick {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto 16px;
		align-items: center;
		column-gap: 12px;
		width: 100%;
		min-height: 58px;
		padding: 8px 12px 8px 10px;
		border: 1px solid var(--line-control);
		border-radius: var(--radius-control);
		background: var(--surface);
		text-align: left;
		cursor: pointer;
	}
	.pick:hover { border-color: var(--ink-faint); }
	.pick[aria-expanded='true'] { border-color: var(--ink); box-shadow: 0 0 0 1px var(--ink); }
	.pick :global(svg) { color: var(--ink-muted); transform: rotate(90deg); }
	.pick[aria-expanded='true'] :global(svg) { transform: rotate(-90deg); }
	.who { min-width: 0; }
	.name {
		display: block;
		font-weight: 600;
		font-size: var(--text-sm);
		line-height: 1.35;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.id {
		display: block;
		font: 400 var(--text-2xs)/1.4 var(--font-mono);
		color: var(--ink-muted);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.price {
		text-align: right;
		font-variant-numeric: tabular-nums;
		font-size: var(--text-sm);
		font-weight: 600;
		line-height: 1.3;
		white-space: nowrap;
	}
	.price small { display: block; font-weight: 400; font-size: var(--text-2xs); color: var(--ink-muted); }
	.effort { max-width: none; }
	/* No select to truncate it: the words wrap inside the effort column. */
	.effort-set { font-size: var(--text-sm); line-height: 1.35; color: var(--ink-muted); }
	.picker-slot { grid-column: 1 / -1; margin: 8px 0 6px; min-width: 0; }
	.video-note { grid-column: 2 / 4; margin: 2px 0 0; }
	.group-note { margin-top: 10px; }
	.group :global(.setting) { padding: 8px 0; border-top: 0; }
	@media (width < 860px) { .card { padding: 16px; } }
	@media (width < 700px) {
		.rowline { grid-template-columns: minmax(0, 1fr); row-gap: 6px; }
		.rowline.media .pick, .video-note { grid-column: 1; }
		/* The closed row stacks its price under the name, like a picker row. */
		.pick { grid-template-columns: auto minmax(0, 1fr) 16px; }
		.pick .price { grid-column: 2; grid-row: 2; text-align: left; white-space: normal; }
		.pick .price small { display: inline; margin-left: 6px; }
		.pick :global(svg) { grid-column: 3; grid-row: 1 / 3; }
	}
</style>
