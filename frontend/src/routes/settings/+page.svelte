<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { refreshShell } from '$lib/shell.svelte';
	import { api } from '$lib/api';
	import ApiKeys from '$lib/components/ApiKeys.svelte';
	import AppUpdates from '$lib/components/AppUpdates.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import InputAffix from '$lib/components/ui/InputAffix.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import SettingRow from '$lib/components/ui/SettingRow.svelte';
	import Tabs from '$lib/components/ui/Tabs.svelte';
	import Switch from '$lib/components/ui/Switch.svelte';
	import MediaChoices from '$lib/components/MediaChoices.svelte';
	import { PROVIDER_LABELS, agentProviderChoices, serverSetsEffort, switchAgentProvider, type AgentRole, type Provider } from '$lib/providers';
	import YoutubeConnect from '$lib/components/YoutubeConnect.svelte';
	import { practiceState, readPracticeSettings, setPractice } from '$lib/practice.svelte';
	import { invalidSetting, numberSettings, settingsTabs, tabForHighlight, wordingRows } from '$lib/settingsTabs';
	import { pickTab } from '$lib/videoTabs';
	import type { Settings } from '$lib/types';
	import { onMount, tick } from 'svelte';

	const efforts = ['low', 'medium', 'high', 'xhigh'];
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
	// A server not restarted since the update answers without the provider fields: Google.
	const onOpenRouter = $derived(wordingRows.some(({ role }) => form?.[`${role}_provider`] === 'openrouter'));

	function chooseAgentProvider(role: AgentRole, provider: string) {
		if (form) Object.assign(form, switchAgentProvider(role, provider as Provider));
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
				narrator_voice: form.narrator_voice
			});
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
				<ApiKeys bind:keys bind:address />
			{:else if active === 'app-updates'}
				<AppUpdates />
			{:else if form}
				<form class="card" onsubmit={save}>
					<fieldset disabled={saving}>
						{#if active === 'advanced'}
							<section id="advanced-settings">
								<h2>Advanced: the names under the hood</h2>
								<p class="muted small">The starting choices work well. Change these only if you know the exact name you want.
									{#if onOpenRouter}A wording step on OpenRouter takes any OpenRouter name, maker first, and is billed what OpenRouter reports.
										Any other name Shortsmith cannot price will be refused, so nothing is spent at an unknown price.
									{:else}A name Shortsmith cannot price will be refused, so nothing is spent at an unknown price.{/if}</p>
								<MediaChoices bind:form />
								<div class="wording">
									<h3>The wording steps, and how hard each one thinks</h3>
									{#each wordingRows as { role, label, hint } (role)}
										<SettingRow {label} {hint} inputId="input-{role}-model">
											<div class="model">
												<select aria-label={`${label} runs on`} value={form[`${role}_provider`] ?? 'google'}
													onchange={(event) => chooseAgentProvider(role, event.currentTarget.value)}>
													{#each agentProviderChoices(role) as provider (provider)}
														<option value={provider}>{PROVIDER_LABELS[provider]}</option>
													{/each}
												</select>
												<input id="input-{role}-model" bind:value={form[`${role}_model`]} required />
												{#if serverSetsEffort(form[`${role}_provider`])}
													<select aria-label={`${label} effort`} disabled value="server">
														<option value="server">Effort: set by the server</option>
													</select>
												{:else}
													<select aria-label={`${label} effort`} bind:value={form[`${role}_effort`]}>
														{#each efforts as effort (effort)}
															<option value={effort}>Effort: {effort === 'xhigh' ? 'extra high' : effort}</option>
														{/each}
													</select>
												{/if}
											</div>
											{#if role === 'reviewer' && form.reviewer_provider === 'openrouter'}
												<p class="muted small video-note">This step sends the whole video to OpenRouter. Pick a model that can watch video.</p>
											{/if}
										</SettingRow>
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
	.wording { padding-block: 14px; border-top: 1px solid var(--line-soft); }
	.wording h3 { color: var(--ink-muted); font: 600 var(--text-xs)/1.5 var(--font-text); }
	.wording :global(.setting) { padding: 8px 0; border-top: 0; }
	.wording :global(.words) { flex-basis: 220px; }
	/* Wide enough for both selects and a readable model name, or it wraps under the label. */
	.wording :global(.control) { flex: 2 1 540px; max-width: 600px; min-width: 0; }
	.model { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 12px; }
	.model input { font: var(--text-compact) var(--font-mono); }
	.video-note { margin: 6px 0 0; }
	footer { border-top: 1px solid var(--line-soft); padding-top: 16px; }
	@media (width < 860px) { .card { padding: 16px; } }
	@media (width < 500px) { .model { grid-template-columns: minmax(0, 1fr); gap: 6px; } }
</style>
