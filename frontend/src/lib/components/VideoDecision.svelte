<script lang="ts">
	import { approvalExplanation, approveLabel } from '$lib/approval';
	import { practiceState } from '$lib/practice.svelte';
	import type { Video } from '$lib/types';
	import Button from './ui/Button.svelte';
	import Field from './ui/Field.svelte';

	let { video, busy, reason = $bindable(), onapprove, onreject }: {
		video: Video; busy: string; reason: string; onapprove: () => void; onreject: () => void;
	} = $props();
</script>

<section class="card card-primary">
	<h2>Your decision</h2>
	<p>{approvalExplanation(video, practiceState.on)}</p>
	<Field label="Reason for rejecting (you may leave this empty)" inputId="input-reject-reason"
		hint="Kept word for word as a lesson for the next video from this recipe."
		help="Anything you write here is kept word for word as a lesson and read when the next video from this recipe is planned.">
		<textarea id="input-reject-reason" bind:value={reason} placeholder="e.g. The opening was too slow"></textarea>
	</Field>
	<div class="row">
		<Button id="approve-video" variant="primary" size="lg" icon="check"
			disabled={!!busy || (!video.practice && !practiceState.known)} onclick={onapprove}>
			{busy === 'approve' ? 'Approving…' : approveLabel(video, practiceState.on)}
		</Button>
		<Button id="reject-video" variant="danger" size="lg" disabled={!!busy} onclick={onreject}>
			{busy === 'reject' ? 'Rejecting…' : 'Reject this video'}
		</Button>
	</div>
</section>

<style>
	section { padding: 20px; }
	h2 { margin-bottom: 4px; }
	p { color: var(--ink-2); margin-bottom: 8px; }
	textarea { max-width: none; }
</style>
