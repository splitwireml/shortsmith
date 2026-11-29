<script lang="ts">
	import type { PipelineInput } from '$lib/types';
	import Field from '../ui/Field.svelte';
	import InputAffix from '../ui/InputAffix.svelte';

	let { value = $bindable() }: { value: PipelineInput } = $props();
</script>

<div class="recipe-fields">
	<Field
		label="Make new videos every"
		help="How often Shortsmith starts a new batch for this recipe on its own. Every 2 days means about 15 batches a month."
		id="field-every-days"
		inputId="input-every-days"
	>
		<InputAffix suffix="days" aria-label="Days between batches" id="input-every-days" type="number" min="1" step="1" required bind:value={value.every_days} />
	</Field>

	<Field
		label="Videos each time"
		help="How many videos to make in each batch. One is a gentle pace to start with."
		id="field-videos-per-run"
		inputId="input-videos-per-run"
	>
		<input
			id="input-videos-per-run"
			type="number"
			min="1"
			step="1"
			required
			bind:value={value.videos_per_run}
		/>
	</Field>

	<Field
		label="Who says yes before publishing?"
		help="“I check every video myself” means nothing is published until you approve it. “Publish on its own above a score” publishes high-scoring videos without waiting, and the rest still wait for you."
		hint={value.approval_mode === 'manual' ? 'Nothing is published until you approve it.' : undefined}
		id="field-approval-mode"
		inputId="input-approval-mode"
	>
		<select id="input-approval-mode" bind:value={value.approval_mode}>
			<option value="manual">I check every video myself</option>
			<option value="auto">Publish on its own above a score</option>
		</select>
	</Field>

	<Field
		label="Who can see the video on YouTube?"
		help="Private: only you. Unlisted: anyone with the link. Public: anyone can find it. Private is a safe way to start."
		hint="Private is a safe way to start."
		id="field-visibility"
		inputId="input-visibility"
	>
		<select id="input-visibility" bind:value={value.visibility}>
			<option value="private">Private — only I can see it</option>
			<option value="unlisted">Unlisted — anyone with the link</option>
			<option value="public">Public — anyone can find it</option>
		</select>
	</Field>
</div>
{#if value.approval_mode === 'auto'}
	<Field
		label="Publish on its own at this score or above (out of 10)"
		help="Finished videos are scored out of 10. At or above this score they publish without waiting for you; below it they still wait. Test videos always wait."
		id="field-auto-approve-score"
		inputId="input-auto-approve-score"
	>
		<input
			id="input-auto-approve-score"
			type="number"
			min="1"
			max="10"
			step="1"
			required
			bind:value={value.auto_approve_score}
		/>
	</Field>
{/if}
<Field
	label="Anything else Shortsmith should know"
	help="Free words for anything else: “always end with a question”, “no scary endings”. These notes are read every time a video is planned."
	hint="These notes are read every time a video is planned."
	id="field-extra-notes"
	inputId="input-extra-notes"
>
	<textarea id="input-extra-notes" bind:value={value.extra_notes}></textarea>
</Field>
