<script lang="ts">
	// Read-only: the plan a video was made from, with each scene's
	// start and end pictures and clip shown beside the scene itself.
	import type { Asset, Clip, VideoDetail } from '$lib/types';
	import { castList, narratedBy, saidLine } from '$lib/voiceStyle';

	type Props = {
		video: VideoDetail;
		assets?: Asset[];
		// Whether voices come from Google, so "Narrated by" names who really speaks.
		voicesFromGoogle?: boolean;
	};

	let { video, assets = [], voicesFromGoogle = false }: Props = $props();

	const namesById = $derived(new Map(assets.map((entry) => [entry.id, entry.name])));
	const cast = $derived(video.plan ? castList(video.plan, assets) : []);

	function namesFor(ids: number[] | undefined): string[] {
		return (ids ?? [])
			.map((id) => namesById.get(id))
			.filter((name): name is string => name !== undefined && name !== '');
	}

	function clipFor(index: number): Clip | undefined {
		return video.clips.find((candidate) => candidate.index === index);
	}

	function clipState(clip: Clip | undefined): string {
		if (!clip) return '';
		if (clip.storage_key) return ' · clip made';
		// No storage_key but a file on disk: flagged for a remake, earlier version kept.
		if (clip.file) return ' · flagged for a remake — the earlier version is shown';
		return ' · clip still to make';
	}
</script>

{#snippet framePicture(key: string, caption: string, alt: string)}
	<figure class="frame-figure">
		<img class="frame-picture" src="/api/media/{key}" {alt} />
		<figcaption class="muted small">{caption}</figcaption>
	</figure>
{/snippet}

{#snippet sceneMedia(clip: Clip | undefined, label: string)}
	{@const startFrame = clip?.start_frame ?? null}
	{@const endFrame = clip?.end_frame ?? null}
	{#if !video.media_deleted_at && (startFrame || endFrame || clip?.file)}
		<div class="scene-media">
			{#if startFrame}
				{@render framePicture(startFrame, 'Start picture', `Start picture for ${label}`)}
			{/if}
			{#if startFrame && endFrame}
				<span class="frame-arrow" aria-hidden="true">→</span>
			{/if}
			{#if endFrame}
				{@render framePicture(endFrame, 'End picture', `End picture for ${label}`)}
			{/if}
			{#if clip?.file}
				<!-- Generated clips carry no caption track to point at. -->
				<!-- svelte-ignore a11y_media_has_caption -->
				<!-- ?v= changes after the one remake round, so a remade clip reloads instead of replaying the earlier file. -->
				<video
					class="clip-player"
					controls
					preload="metadata"
					src="/api/media/{clip.file}?v={clip.storage_key ? video.review_rounds : 0}"
				>
					Your browser cannot play this clip here.
				</video>
			{/if}
		</div>
	{/if}
{/snippet}

<section class="card stack">
	<h2>The plan it was made from</h2>
	{#if video.plan}
		{#if video.plan.hook}
			<p><strong>Opening hook:</strong> {video.plan.hook}</p>
		{/if}
		{#if video.plan.description}
			<p><strong>Words for YouTube:</strong> {video.plan.description}</p>
		{/if}
		{#if video.plan.tags && video.plan.tags.length > 0}
			<p><strong>Labels:</strong> {video.plan.tags.join(', ')}</p>
		{/if}
		{#if video.plan.style_bible}
			<p><strong>Look and feel:</strong> {video.plan.style_bible}</p>
		{/if}
		{#if video.plan.thumbnail_prompt}
			<p><strong>Thumbnail idea:</strong> {video.plan.thumbnail_prompt}</p>
		{/if}
		{#if cast.length > 0}
			<h3>Who speaks</h3>
			<ul class="cast-list">
				{#each cast as member, index (index)}
					<!-- Strings, not plain text: Svelte drops a leading space in a block or tag. -->
					{@const voice = member.voice ? ` — ${member.voice}` : ''}
					{@const look = member.look ? ` (${member.look})` : ''}
					<li>
						<strong>{member.name}</strong>{voice}{look}{#if member.yours}<span class="muted"
								>{' · your character'}</span
							>{/if}
					</li>
				{/each}
			</ul>
		{/if}
		{#if video.plan.scenes && video.plan.scenes.length > 0}
			<h3>Scenes</h3>
			<ol class="scene-list">
				{#each video.plan.scenes as scene, index (index)}
					{@const clip = clipFor(index)}
					{@const withNames = namesFor(scene.asset_ids)}
					{@const narrator = narratedBy(scene, video.plan, assets, voicesFromGoogle)}
					<li>
						<strong>Scene {index + 1}</strong>{scene.seconds
							? ` (${scene.seconds} seconds)`
							: ''}: {scene.prompt ?? ''}<span class="muted">{clipState(clip)}</span>
						{#if scene.narration}<br /><span class="muted">Says: “{scene.narration}”</span>{/if}
						{#if withNames.length > 0}<br /><span class="muted"
								>With: {withNames.join(', ')}</span
							>{/if}
						{#if narrator}<br /><span class="muted">Narrated by {narrator}</span>{/if}
						{#each scene.lines ?? [] as line, lineIndex (lineIndex)}<br /><span class="muted"
								>{saidLine(line)}</span
							>{/each}
						{@render sceneMedia(clip, `scene ${index + 1}`)}
					</li>
				{/each}
			</ol>
		{:else if video.clips.length > 0}
			<h3>Clips</h3>
			<ul>
				{#each video.clips as clip (clip.id)}
					<li>
						Clip {clip.index + 1} — {clip.seconds} seconds{clipState(clip)}
						{@render sceneMedia(clip, `clip ${clip.index + 1}`)}
					</li>
				{/each}
			</ul>
		{/if}
	{:else}
		<p class="muted">No plan yet. The plan is written as the first step.</p>
	{/if}
</section>

<style>
	.scene-list,
	.cast-list {
		margin: 0;
		padding-left: 1.4rem;
	}

	.scene-media {
		display: flex;
		gap: 0.6rem;
		align-items: flex-start;
		flex-wrap: wrap;
		margin-top: 0.5rem;
	}

	.frame-figure {
		margin: 0;
		flex: none;
		text-align: center;
	}

	.frame-picture {
		display: block;
		width: 4.5rem;
		aspect-ratio: 9 / 16;
		object-fit: cover;
		border-radius: 8px;
		border: 1px solid var(--line);
		background: var(--wash);
	}

	.frame-arrow {
		align-self: center;
		color: var(--ink-soft);
	}

	.clip-player {
		display: block;
		width: min(10rem, 100%);
		aspect-ratio: 9 / 16;
		background: #000;
		border-radius: 8px;
		flex: none;
	}
</style>
