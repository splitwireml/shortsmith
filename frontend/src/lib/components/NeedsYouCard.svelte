<script lang="ts">
	import { approveLabel } from '$lib/approval';
	import { timeAgo } from '$lib/format';
	import { practiceState } from '$lib/practice.svelte';
	import { videoThumbnail, type VideoRow } from '$lib/videoRows';
	import { videoDuration } from '$lib/videoSteps';
	import Button from './ui/Button.svelte';
	import ConfirmDialog from './ui/ConfirmDialog.svelte';
	import Field from './ui/Field.svelte';
	import Money from './ui/Money.svelte';
	import Thumb from './ui/Thumb.svelte';

	let { row, busy, onapprove, onreject }: {
		row: VideoRow; busy: 'approve' | 'reject' | undefined;
		onapprove: () => void; onreject: (reason: string) => void;
	} = $props();

	const video = $derived(row.video);
	const title = $derived(video.title || 'A new video');
	const href = $derived(`/videos/${video.id}`);
	const reasonId = $derived(`home-reject-reason-${video.id}`);
	let rejecting = $state(false);
	let reason = $state('');
</script>

<article class="card">
	<a class="watch" {href} aria-label={`Watch ${title}`}>
		<Thumb src={videoThumbnail(video)}
			alt="" ratio="9/16" width={90} play duration={videoDuration(video)} />
	</a>
	<div class="copy">
		<p class="muted small">{row.recipe ?? 'A recipe'} · started {timeAgo(video.created_at)}</p>
		<h3><a {href}>{title}</a></h3>
		{#if video.plan?.hook}<p class="hook">{video.plan.hook}</p>{/if}
		<div class="facts">
			{#if typeof video.review?.score === 'number'}
				<span><span class="muted">Quality</span> <strong>{video.review.score} out of 10</strong></span>
			{/if}
			{#if row.cost !== null}
				<span><span class="muted">Cost</span> <strong><Money usd={row.cost} /></strong></span>
			{/if}
		</div>
	</div>
	<div class="actions">
		<Button variant="primary" disabled={!!busy || (!video.practice && !practiceState.known)} onclick={onapprove}>
			{busy === 'approve' ? 'Approving…' : approveLabel(video, practiceState.on)}
		</Button>
		<Button variant="danger" disabled={!!busy} onclick={() => (rejecting = true)}>
			{busy === 'reject' ? 'Rejecting…' : 'Reject'}
		</Button>
	</div>

	<ConfirmDialog open={rejecting} title="Reject this video?" message="It will not be published."
		confirmLabel="Reject this video" danger onclose={() => (rejecting = false)}
		onconfirm={() => onreject(reason)}>
		<div class="reason">
			<Field label="Reason for rejecting (you may leave this empty)" inputId={reasonId}
				help="Anything you write here is kept word for word as a lesson and read when the next video from this recipe is planned.">
				<textarea id={reasonId} bind:value={reason} placeholder="e.g. The opening was too slow"></textarea>
			</Field>
		</div>
	</ConfirmDialog>
</article>

<style>
	article { display: grid; grid-template-columns: auto minmax(0, 1fr) minmax(170px, 27%); gap: 18px; padding: 14px; }
	.watch { align-self: start; display: flex; border-radius: var(--radius-control); }
	.copy { min-width: 0; display: flex; flex-direction: column; gap: 6px; overflow-wrap: anywhere; }
	h3, p { margin: 0; }
	h3 a { text-decoration: none; }
	h3 a:hover { text-decoration: underline; }
	.hook { color: var(--ink-2); }
	.facts { display: flex; gap: 8px; flex-wrap: wrap; padding-top: 8px; margin-top: auto; font-size: var(--text-xs); }
	.facts > span { padding: 3px 10px; border-radius: var(--radius-nav); background: var(--bg); }
	.actions { display: grid; align-content: center; gap: 8px; }
	.reason { margin-top: 12px; }
	@media (width < 1100px) {
		article { grid-template-columns: auto minmax(0, 1fr); gap: 12px; }
		.actions { grid-column: 1 / -1; grid-template-columns: 1fr 1fr; }
	}
</style>
