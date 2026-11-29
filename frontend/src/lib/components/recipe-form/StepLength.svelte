<script lang="ts">
	import type { PipelineInput } from '$lib/types';
	import Field from '../ui/Field.svelte';
	import InputAffix from '../ui/InputAffix.svelte';
	import SettingRow from '../ui/SettingRow.svelte';
	import Switch from '../ui/Switch.svelte';

	let { value = $bindable() }: { value: PipelineInput } = $props();

	const clipMax = $derived(value.keyframes ? 10 : 15);
	// A preset's stored length is capped for display only, until edited.
	const shownClipSeconds = $derived(value.keyframes && value.clip_seconds > 10 && value.clip_seconds <= 15 ? 10 : value.clip_seconds);

	function setClipSeconds(seconds: string | number | undefined) {
		value.clip_seconds = seconds === undefined ? NaN : Number(seconds);
	}
</script>

<div class="recipe-fields">
	<Field
		label="How long should each video be?"
		help="Between 15 and 60 seconds. Shorter is cheaper; longer fits a fuller story. The estimate below updates as you type."
		hint="Between 15 and 60. Shorter is cheaper."
		id="field-target-seconds"
		inputId="input-target-seconds"
	>
		<InputAffix suffix="seconds" aria-label="Video length in seconds"
			id="input-target-seconds"
			type="number"
			min="15"
			max="60"
			step="1"
			required
			bind:value={value.target_seconds}
		/>
	</Field>

	<Field
		label="Video size"
		help="Bigger sizes look sharper and cost more per second. 1080p is the usual choice; the estimate below updates when you change it."
		hint="Bigger sizes look sharper and cost more per second."
		id="field-video-resolution"
		inputId="input-video-resolution"
	>
		<select id="input-video-resolution" bind:value={value.video_resolution}>
			<option value="360p">360p (cheapest)</option>
			<option value="720p">720p</option>
			<option value="1080p">1080p (usual)</option>
			<option value="4k">4k (most costly)</option>
		</select>
	</Field>
</div>

<div id="field-keyframes">
	<SettingRow label="Smooth scenes" inputId="input-keyframes"
		hint="Draws a start and an end picture for every clip first, so scenes join smoothly and match your characters. About 7 cents per clip outside practice mode.">
		<Switch id="input-keyframes" label="Smooth scenes" checked={value.keyframes}
			onchange={(checked) => (value.keyframes = checked)} />
	</SettingRow>
	<details class="switch-help">
		<summary>What is this?</summary>
		<p>Draws a start and an end picture for every clip first. This makes scenes join smoothly and keeps your characters looking the same. With Smooth scenes on, clips are at most 10 seconds.</p>
	</details>
</div>
<div class="recipe-fields">
	<Field
		label="Clip length"
		help={value.keyframes
			? 'A video is made of short clips joined together, and this sets how long each one is, so it decides how many clips a video needs: a 30-second video with 10-second clips is 3 clips. Longer clips mean fewer joins. With Smooth scenes on, clips are at most 10 seconds, so a video simply gets more, shorter clips.'
			: 'A video is made of short clips joined together, and this sets how long each one is, so it decides how many clips a video needs: a 30-second video with 15-second clips is 2 clips. Longer clips mean fewer joins. The video maker cannot make more than 15 seconds at once.'}
		id="field-clip-seconds"
		inputId="input-clip-seconds"
	>
		<InputAffix suffix="seconds" aria-label="Clip length in seconds"
			id="input-clip-seconds"
			type="number"
			min="3"
			max={clipMax}
			step="1"
			required
			bind:value={() => shownClipSeconds, setClipSeconds}
		/>
		{#if value.keyframes}
			<p class="muted small clip-note">
				Smooth scenes is on, so clips are at most 10 seconds. Videos simply get more, shorter
				clips.
			</p>
		{/if}
	</Field>

	<Field
		label="Clip length leeway: ±{value.clip_buffer_pct}%"
		help="Lets the planner make each clip a little shorter or longer than the length above, to suit the scene. 0% means every clip is exactly that length. Clips never go past {clipMax} seconds with these choices."
		hint="Lets the planner make each clip a little shorter or longer, to suit the scene."
		id="field-clip-buffer"
		inputId="input-clip-buffer"
	>
		<input
			id="input-clip-buffer"
			type="range"
			min="0"
			max="20"
			step="1"
			bind:value={value.clip_buffer_pct}
		/>
	</Field>
</div>
<style>
	input[type='range'] { accent-color: var(--ink); }
</style>
