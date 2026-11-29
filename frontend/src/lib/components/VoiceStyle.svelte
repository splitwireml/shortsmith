<script lang="ts">
	// Who speaks in this recipe's videos. Off is "legacy": videos speak as
	// they did before this choice existed. The narrator's fields stay in the
	// form while hidden, so switching back and forth never loses a name.
	import type { PipelineInput } from '$lib/types';
	import Field from './ui/Field.svelte';
	import RadioCards from './ui/RadioCards.svelte';
	import SettingRow from './ui/SettingRow.svelte';
	import Switch from './ui/Switch.svelte';

	const voices = [
		{ id: 'narrator', label: 'A narrator' },
		{ id: 'characters', label: 'The characters, like a scene from a show' }
	];

	let { value = $bindable() }: { value: PipelineInput } = $props();
</script>

<div id="field-voice-style">
	<SettingRow label="Choose who speaks" inputId="input-voice-style"
		hint="Left off, videos speak just as they always have.">
		<Switch id="input-voice-style" label="Choose who speaks" checked={value.voice_style !== 'legacy'}
			onchange={(on) => (value.voice_style = on ? 'narrator' : 'legacy')} />
	</SettingRow>
	<details class="switch-help">
		<summary>What is this?</summary>
		<p>Choose a narrator with a name and a voice you describe, or have the characters speak on screen in their own voices.</p>
	</details>
</div>

{#if value.voice_style !== 'legacy'}
	<Field label="Who speaks?"
		help="With a narrator, narration plays over the pictures. With the characters, several people talk on screen, each in their own voice, like a scene from a show.">
		<div class="choices">
			<RadioCards label="Who speaks?" items={voices} selected={value.voice_style}
				onselect={(id) => (value.voice_style = id === 'characters' ? 'characters' : 'narrator')} />
		</div>
	</Field>

	{#if value.voice_style === 'narrator'}
		<div class="recipe-fields">
			<Field
				label="Narrator's name"
				help="A name for the storyteller, such as “Nova”. They narrate unless one of this recipe's characters with a made voice is picked for a scene. The name and the words under “How they sound” go with every clip they narrate, so the voice is likely to stay the same from clip to clip, though nothing can promise it."
				id="field-narrator-name"
				inputId="input-narrator-name"
			>
				<input id="input-narrator-name" bind:value={value.narrator_name} required placeholder="e.g. Nova" />
			</Field>

			<Field
				label="How they sound"
				help="A few words about the voice, such as “a warm, clear female voice, friendly and calm, at a steady pace”. The same words go with every clip they narrate, so the voice is likely to stay the same, though nothing can promise it. While voices come from a company other than Google, the narrator voice in Settings speaks instead."
				id="field-narrator-voice"
				inputId="input-narrator-voice"
			>
				<textarea id="input-narrator-voice" bind:value={value.narrator_voice_prompt}></textarea>
			</Field>
		</div>
	{:else}
		<p class="muted small characters-note">
			Several people talk on screen, each in their own voice. If this recipe has characters of its
			own, their looks and voice words are used; otherwise each video makes up its own cast. Your
			own characters only work while clips, pictures and voices all come from Google, as before.
		</p>
	{/if}
{/if}

<style>
	.choices :global(fieldset) { grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); }
	.characters-note { max-width: 34rem; }
</style>
