<script lang="ts">
	import { practiceState } from '$lib/practice.svelte';
	import type { VideoDetail } from '$lib/types';
	import { canPublishAsIs, clipProgress } from '$lib/videoSteps';
	import Button from './ui/Button.svelte';
	import ConfirmDialog from './ui/ConfirmDialog.svelte';

	let { video, busy, onretry, onpublish }: {
		video: VideoDetail; busy: string; onretry: () => void; onpublish: () => void;
	} = $props();
	let confirming = $state(false);

	const made = $derived(clipProgress(video.clips).done);
	const canPublish = $derived(canPublishAsIs(video));
	const publishLabel = $derived(video.practice ? 'Publish practice video as it is'
		: practiceState.on ? 'Publish as it is (nothing uploaded)' : 'Publish as it is');
</script>

<section class="card card-primary stack">
	<h2>Why it stopped</h2>
	<p>{video.error || 'The reason was not recorded.'}</p>
	<div class="row">
		<Button id="retry-video" variant="primary" size="lg" icon="redo" disabled={!!busy || !video.failed_status} onclick={onretry}>
			{busy === 'retry' ? 'Starting again…' : 'Retry'}
		</Button>
		{#if canPublish}
			<Button id="publish-as-is-video" size="lg" disabled={!!busy || (!video.practice && !practiceState.known)}
				onclick={() => (confirming = true)}>
				{busy === 'publish-as-is' ? 'Publishing as it is…' : publishLabel}
			</Button>
		{/if}
	</div>
	<p class="muted small">Finished clips are kept, so retrying never pays for them twice. Clips flagged for a remake are made again.</p>
	{#if canPublish}
		<p class="muted small">Joins the {made} clip{made === 1 ? '' : 's'} already made, skips the missing ones and the quality check, and publishes.</p>
	{/if}
</section>

<ConfirmDialog open={confirming && canPublish} title="Publish as it is?"
	message={video.practice || practiceState.on
		? 'This finishes the practice run and nothing will be uploaded to YouTube.'
		: 'It will be published without the missing clips and without the quality check.'}
	confirmLabel="Publish as it is" onclose={() => (confirming = false)} onconfirm={onpublish} />

<style>
	section { padding: 20px; }
	h2, p { margin-bottom: 0; }
</style>
