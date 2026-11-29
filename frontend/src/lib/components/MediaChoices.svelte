<script lang="ts">
	// Settings' Advanced rows for clips, pictures and voices: who makes
	// them (“Made by”), the model name, and the narrator voice.
	import Notice from './ui/Notice.svelte';
	import SettingRow from './ui/SettingRow.svelte';
	import {
		PROVIDER_LABELS,
		charactersAllowed,
		providerChoices,
		switchProvider,
		type MediaKind,
		type Provider
	} from '$lib/providers';
	import type { Settings } from '$lib/types';

	let { form = $bindable() }: { form: Settings } = $props();

	const ROWS: { kind: MediaKind; label: string; maker: string; help: string }[] = [
		{
			kind: 'video',
			label: 'Clips',
			maker: 'Clips made by',
			help: 'Set clip length and size on each recipe.'
		},
		{
			kind: 'image',
			label: 'Pictures',
			maker: 'Pictures made by',
			help: 'Makes thumbnails and start and end pictures.'
		},
		{
			kind: 'voice',
			label: 'Voices',
			maker: 'Voices made by',
			help: 'With providers other than Google, the narrator speaks every line.'
		}
	];

	function choose(kind: MediaKind, provider: string) {
		Object.assign(form, switchProvider(kind, provider as Provider));
	}
</script>

<div id="media-choices">
	<h3>Who makes the clips, pictures and voices</h3>
	<p class="muted small">
		Add keys for OpenRouter, Sunra, OpenAI or your own server under <a href="/settings?highlight=api-keys">API keys</a>.
		Practice mode can try their clips, pictures and voices for free without keys.
	</p>
	{#each ROWS as row (row.kind)}
		<SettingRow label={row.label} inputId="input-{row.kind}-model" hint={row.help}>
			<div class="choice">
				<select aria-label={row.maker} value={form[`${row.kind}_provider`]}
					onchange={(event) => choose(row.kind, event.currentTarget.value)}>
					{#each providerChoices(row.kind) as provider (provider)}
						<option value={provider}>{PROVIDER_LABELS[provider]}</option>
					{/each}
				</select>
				<input id="input-{row.kind}-model" bind:value={form[`${row.kind}_model`]} required />
			</div>
		</SettingRow>
	{/each}

	{#if form.voice_provider !== 'google'}
		<SettingRow label="Narrator voice" inputId="input-narrator-voice"
			hint="The ready-made voice that speaks every narrated line while voices come from another provider. Changing who makes voices fills it in: Kore for OpenRouter and Sunra, alloy for OpenAI or your own server.">
			<input id="input-narrator-voice" bind:value={form.narrator_voice} required />
		</SettingRow>
	{/if}

	{#if !charactersAllowed(form)}
		<Notice tone="warn">Characters and settings only work when clips, pictures and voices all come from Google.</Notice>
	{/if}
</div>

<style>
	#media-choices { border-top: 1px solid var(--line-soft); padding-block: 14px; }
	h3 { font: 600 var(--text-xs)/1.5 var(--font-text); color: var(--ink-muted); }
	#media-choices :global(.setting) { padding: 8px 0; border-top: 0; }
	#media-choices :global(.words) { flex-basis: 245px; }
	#media-choices :global(.control) { max-width: 575px; flex: 3 1 300px; min-width: 0; }
	.choice { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.8fr); gap: 12px; }
	input { font-family: var(--font-mono); font-size: var(--text-compact); }
	@media (width < 500px) { .choice { grid-template-columns: minmax(0, 1fr); gap: 6px; } }
</style>
