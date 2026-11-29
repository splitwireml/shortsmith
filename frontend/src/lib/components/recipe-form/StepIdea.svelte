<script lang="ts">
	import type { PipelineInput } from '$lib/types';
	import Field from '../ui/Field.svelte';

	let { value = $bindable() }: { value: PipelineInput } = $props();
</script>

<div class="recipe-fields">
	<Field
		label="Recipe name"
		help="A short name so you can tell your recipes apart, such as “Cat facts”. Viewers never see it."
		hint="So you can tell your recipes apart. Viewers never see it."
		id="field-name"
		inputId="input-name"
	>
		<input id="input-name" bind:value={value.name} required placeholder="e.g. Cat facts" />
	</Field>

	<Field
		label="What are the videos about?"
		help="The subject in a few words, such as “cute animal moments”. Every idea for this recipe stays on this subject."
		hint="Every idea for this recipe stays on this subject."
		id="field-niche"
		inputId="input-niche"
	>
		<input id="input-niche" bind:value={value.niche} required placeholder="e.g. Cute animal moments" />
	</Field>

	<Field
		label="What should this achieve?"
		help="The aim in one sentence, such as “teach one surprising idea per video”. It keeps every video pulling in the same direction."
		id="field-objective"
		inputId="input-objective"
	>
		<textarea id="input-objective" bind:value={value.objective} required></textarea>
	</Field>

	<Field
		label="Who is it for?"
		help="The people you hope will watch, such as “families with young children”. Wording and pace are shaped to suit them."
		id="field-audience"
		inputId="input-audience"
	>
		<textarea id="input-audience" bind:value={value.audience} required></textarea>
	</Field>
</div>
<Field
	label="Region and language notes"
	help="Anything about place or wording that matters, such as “plain international English” or “give sizes in metric and imperial”. Leave empty if nothing special applies."
	id="field-region-notes"
	inputId="input-region-notes"
>
	<textarea placeholder="e.g. Plain international English. Give sizes in metric and imperial." id="input-region-notes" bind:value={value.region_notes}></textarea>
</Field>
