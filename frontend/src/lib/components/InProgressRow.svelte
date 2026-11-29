<script lang="ts">
	import { timeAgo } from '$lib/format';
	import { statusLabel } from '$lib/status';
	import type { Clip } from '$lib/types';
	import type { VideoRow } from '$lib/videoRows';
	import { clipProgress, videoSteps } from '$lib/videoSteps';
	import Money from './ui/Money.svelte';
	import StepTrack from './ui/StepTrack.svelte';

	let { row, clips }: { row: VideoRow; clips?: Clip[] } = $props();
	const video = $derived(row.video);
	const track = $derived(videoSteps({ ...video, clips }));
	const progress = $derived(video.status === 'generating' && clips ? clipProgress(clips) : null);
	const step = $derived(track?.findIndex(({ state }) => state === 'current') ?? -1);
</script>

<article class="card">
	<div class="name">
		<a href="/videos/{video.id}">{video.title || 'A new video'}</a>
		<p class="muted small">{row.recipe ?? 'A recipe'} · started {timeAgo(video.created_at)}</p>
	</div>
	{#if track}
		<div class="progress">
			<div class="row-between small">
				<strong>{statusLabel(video.status)}{#if progress?.total} · {progress.done} of {progress.total} done{/if}</strong>
				{#if step >= 0}<span class="muted">Step {step + 1} of {track.length}</span>{/if}
			</div>
			<StepTrack steps={track} />
		</div>
	{/if}
	<div class="spend">
		<strong>{#if row.cost === null}—{:else}<Money usd={row.cost} />{/if}</strong>
		<p class="muted small">spent so far</p>
	</div>
</article>

<style>
	article { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 24px; padding: 15px 18px; }
	.name { flex: 1 1 180px; min-width: 0; overflow-wrap: anywhere; }
	.name a { font-weight: 600; text-decoration: none; }
	.name a:hover { text-decoration: underline; }
	.progress { flex: 2 1 240px; min-width: 0; }
	.progress strong { color: var(--busy-ink); }
	.progress .row-between { gap: 2px 12px; margin-bottom: 5px; }
	.spend { margin-left: auto; text-align: right; }
	p { margin: 0; }
</style>
