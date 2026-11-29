<script lang="ts">
	import type { PipelineInput } from '$lib/types';
	import Field from '../ui/Field.svelte';
	import VoiceStyle from '../VoiceStyle.svelte';

	let { value = $bindable() }: { value: PipelineInput } = $props();
</script>

<div class="recipe-fields">
	<Field
		label="Kind of video and tone"
		help="The style of telling, such as “gentle explainer” or “silly comedy sketch”, and how it should feel: warm, calm, cheeky."
		hint="The style of telling, and how it should feel: warm, calm, cheeky."
		id="field-genre"
		inputId="input-genre"
	>
		<input id="input-genre" bind:value={value.genre} required placeholder="e.g. Gentle explainer" />
	</Field>

	<Field
		label="How should it look?"
		help="A few words about the pictures, such as “soft friendly cartoon animals in bright colours”. The same look is used in every clip."
		hint="The same look is used in every clip."
		id="field-art-style"
		inputId="input-art-style"
	>
		<textarea id="input-art-style" bind:value={value.art_style} required></textarea>
	</Field>
</div>
<VoiceStyle bind:value />
