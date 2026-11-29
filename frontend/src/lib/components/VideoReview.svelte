<script lang="ts">
	import type { VideoDetail } from '$lib/types';
	import Icon from './ui/Icon.svelte';

	let { video, remade }: { video: VideoDetail; remade: number[] } = $props();
</script>

<section class="card review">
	<div>
		<h2>Quality check</h2>
		{#if typeof video.review?.score === 'number'}
			<p><strong>{video.review.score}</strong> <span class="muted small">out of 10</span></p>
		{/if}
	</div>
	<div class="notes">
		{#if video.review}
			{#if video.review.summary}<p>{video.review.summary}</p>{/if}
			{#each remade as index (index)}
				<p class="note"><Icon name="redo" size={16} /> <span>Scene {index + 1} was made again once.</span></p>
			{/each}
			{#if video.review.bad_clips?.length}
				<h3>Clips that were flagged</h3>
				<ul>
					{#each video.review.bad_clips as bad, index (index)}
						<li>Clip {(bad.index ?? index) + 1}: {bad.problem ?? 'something looked wrong'}</li>
					{/each}
				</ul>
				<p class="muted small">A flagged clip is made again once, then the video is checked a final time.</p>
			{/if}
		{:else}
			<p class="muted">Not checked yet. The finished video is watched and scored out of 10.</p>
		{/if}
	</div>
</section>

<style>
	.review { display: flex; flex-wrap: wrap; gap: 8px 22px; }
	.notes { flex: 1 1 240px; min-width: 0; display: grid; align-content: start; gap: 8px; }
	h2 { color: var(--ink-muted); font: 600 var(--text-xs) var(--font-text); margin-bottom: 4px; }
	p, h3, ul { margin: 0; }
	strong { font: 600 var(--text-stat)/1 var(--font-display); }
	.note { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: var(--radius-nav); background: var(--bg); font-size: var(--text-xs); font-weight: 600; }
</style>
