<script lang="ts">
	// Who speaks in this recipe's videos. Off is "legacy": videos speak as
	// they did before this choice existed. The narrator's fields stay in the
	// form while hidden, so switching back and forth never loses a name.
	import type { PipelineInput } from '$lib/types';
	import Field from './ui/Field.svelte';

	let { value = $bindable() }: { value: PipelineInput } = $props();
</script>

<Field
	label="Choose who speaks"
	help="Left off, videos speak just as they always have. Turn it on to choose who talks in this recipe's videos: a narrator with a name and a voice you describe, or the characters themselves, talking on screen like a scene from a show."
	id="field-voice-style"
	inputId="input-voice-style"
>
	<input
		id="input-voice-style"
		type="checkbox"
		bind:checked={
			() => value.voice_style !== 'legacy',
			(on) => (value.voice_style = on ? 'narrator' : 'legacy')
		}
	/>
	{#if value.voice_style === 'legacy'}
		<p class="muted small switch-note">Videos speak as before.</p>
	{/if}
</Field>

{#if value.voice_style !== 'legacy'}
	<Field
		label="Who speaks?"
		help="With a narrator, the narration plays over the pictures. Your named narrator speaks it, though one of this recipe's characters with a made voice may narrate a scene. With the characters, several people talk on screen, each in their own voice, like a scene from a show, with no narrator."
	>
		<div class="choices" role="radiogroup" aria-label="Who speaks?">
			<label class="choice">
				<input type="radio" value="narrator" bind:group={value.voice_style} />
				A narrator
			</label>
			<label class="choice">
				<input type="radio" value="characters" bind:group={value.voice_style} />
				The characters, like a scene from a show
			</label>
		</div>
	</Field>

	{#if value.voice_style === 'narrator'}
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
	{:else}
		<p class="muted small characters-note">
			Several people talk on screen, each in their own voice. If this recipe has characters of its
			own, their looks and voice words are used; otherwise each video makes up its own cast. Your
			own characters only work while clips, pictures and voices all come from Google, as before.
		</p>
	{/if}
{/if}

<style>
	.switch-note {
		margin: 0.4rem 0 0;
	}

	.choices {
		display: grid;
		gap: 0.45rem;
	}

	.choice {
		display: flex;
		gap: 0.6rem;
		align-items: center;
		cursor: pointer;
	}

	/* The page-wide input style is for text boxes; a radio keeps its own size. */
	.choice input {
		width: auto;
		margin: 0;
		transform: scale(1.3);
		accent-color: var(--primary);
	}

	.characters-note {
		max-width: 34rem;
	}
</style>
