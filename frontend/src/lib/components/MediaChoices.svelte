<script lang="ts">
	// Settings' Advanced rows for clips, pictures and voices: who makes
	// them (“Made by”), the model name, and the narrator voice.
	import Field from '$lib/components/Field.svelte';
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

	const KEYS =
		'Keys never go in the app: add OPENROUTER_API_KEY, SUNRA_API_KEY or OPENAI_API_KEY to the .env file (and OPENAI_BASE_URL for another OpenAI-compatible server), then restart. Practice mode tries any of them free, with no key.';

	const ROWS: { kind: MediaKind; label: string; maker: string; help: string }[] = [
		{
			kind: 'video',
			label: 'Making the moving clips',
			maker: 'Clips made by',
			help: `Makes each video clip. Changing who makes them fills in that company's starting name, which you can still change; Google's is gemini-omni-1.2-flash. OpenAI makes no videos. Video size and clip length are set on each recipe. ${KEYS}`
		},
		{
			kind: 'image',
			label: 'Making the pictures',
			maker: 'Pictures made by',
			help: `Makes the thumbnail viewers see first and the start and end pictures. Changing who makes them fills in that company's starting name; Google's is gemini-nano-banana-2.1, and other known Google names are gemini-3.1-flash-image, gemini-3.1-flash-lite-image and gemini-3-pro-image. ${KEYS}`
		},
		{
			kind: 'voice',
			label: 'Making voices',
			maker: 'Voices made by',
			help: `With Google, makes a character's voice and speaks narration in it. With another company, the narrator voice speaks every narrated line over the clip instead. Changing who makes them fills in that company's starting name; Google's is gemini-3.8-flash-tts. OpenAI's speech models stop working on 6 January 2027, and OpenAI names no replacement for them. ${KEYS}`
		}
	];

	function choose(kind: MediaKind, provider: string) {
		Object.assign(form, switchProvider(kind, provider as Provider));
	}
</script>

<div id="media-choices">
	<h3>Who makes the clips, pictures and voices</h3>
	{#each ROWS as row (row.kind)}
		<Field label={row.label} help={row.help} inputId="input-{row.kind}-model">
			<label class="made-by">
				{row.maker}
				<select
					value={form[`${row.kind}_provider`]}
					onchange={(event) => choose(row.kind, event.currentTarget.value)}
				>
					{#each providerChoices(row.kind) as provider (provider)}
						<option value={provider}>{PROVIDER_LABELS[provider]}</option>
					{/each}
				</select>
			</label>
			<input id="input-{row.kind}-model" bind:value={form[`${row.kind}_model`]} required />
		</Field>
	{/each}

	{#if form.voice_provider !== 'google'}
		<Field
			label="Narrator voice"
			help="The ready-made voice that speaks every narrated line while voices come from OpenRouter, Sunra or OpenAI. Changing who makes voices fills it in: Kore for OpenRouter and Sunra (other Gemini voices include Puck and Zephyr), alloy for OpenAI (others include coral, nova and sage)."
			inputId="input-narrator-voice"
		>
			<input id="input-narrator-voice" bind:value={form.narrator_voice} required />
		</Field>
	{/if}

	{#if !charactersAllowed(form)}
		<p class="google-only">
			Characters and settings only work when clips, pictures and voices all come from Google.
		</p>
	{/if}
</div>

<style>
	/* Set apart from the wording models that follow it in Advanced. */
	#media-choices {
		border-bottom: 1px solid var(--line);
		margin-bottom: 1rem;
	}

	h3 {
		margin-bottom: 0.8rem;
	}

	.made-by {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.3rem 0.6rem;
		margin-bottom: 0.4rem;
	}

	.made-by select {
		width: auto;
	}

	.google-only {
		background: var(--amber-bg);
		border: 1px solid var(--amber-line);
		color: var(--amber-ink);
		border-radius: 10px;
		padding: 0.6rem 0.9rem;
		max-width: 34rem;
		font-weight: 600;
	}
</style>
