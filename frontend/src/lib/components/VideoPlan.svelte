<script lang="ts">
	import type { Asset, Clip, VideoDetail } from '$lib/types';
	import { clipWasFlagged } from '$lib/videoSteps';
	import { castList, narratedBy, saidLine } from '$lib/voiceStyle';
	import Icon from './ui/Icon.svelte';
	import Thumb from './ui/Thumb.svelte';
	import Badge from './ui/Badge.svelte';

	let { video, assets = [], voicesFromGoogle = false, remade }: {
		video: VideoDetail; assets?: Asset[]; voicesFromGoogle?: boolean; remade: number[];
	} = $props();
	let playing = $state<number | null>(null);

	const namesById = $derived(new Map(assets.map(({ id, name }) => [id, name])));
	const clipsByIndex = $derived(new Map(video.clips.map((clip) => [clip.index, clip])));
	const cast = $derived(video.plan ? castList(video.plan, assets) : []);
	const scenes = $derived(video.plan?.scenes ?? []);
</script>

{#snippet media(clip: Clip, label: string)}
	{#if !video.media_deleted_at && (clip.start_frame || clip.end_frame || clip.file)}
		<div class="media">
			{#if clip.start_frame}
				<Thumb src="/api/media/{clip.start_frame}" alt={`Start picture for ${label}`} width={32} ratio="9/16" />
			{/if}
			{#if clip.start_frame && clip.end_frame}<Icon name="arrow-right" size={12} />{/if}
			{#if clip.end_frame}
				<Thumb src="/api/media/{clip.end_frame}" alt={`End picture for ${label}`} width={32} ratio="9/16" />
			{/if}
			{#if clip.file}
				<button type="button" class="clip-toggle" aria-label={playing === clip.id ? `Hide ${label} clip` : `Watch ${label} clip`}
					aria-expanded={playing === clip.id} onclick={() => (playing = playing === clip.id ? null : clip.id)}>
					<Thumb src={clip.start_frame ? `/api/media/${clip.start_frame}` : null} alt="" width={32} ratio="9/16" />
					<span class="clip-mark"><Icon name={playing === clip.id ? 'x' : 'play'} size={14} /></span>
				</button>
			{/if}
		</div>
	{/if}
{/snippet}

{#snippet clipPlayer(clip: Clip | undefined)}
	{#if clip?.file && playing === clip.id && !video.media_deleted_at}
		<!-- Generated clips do not have a caption track. Bump the URL after a remake. -->
		<!-- svelte-ignore a11y_media_has_caption -->
		<video class="clip-player" controls preload="metadata" src="/api/media/{clip.file}?v={clip.storage_key ? video.review_rounds : 0}">
			Your browser cannot play this clip here.
		</video>
	{/if}
{/snippet}

<section class="card stack">
	<h2>The plan it was made from</h2>
	{#if video.plan}
		<dl class="plan">
			{#if video.plan.hook}<div><dt>Opening hook</dt><dd>{video.plan.hook}</dd></div>{/if}
			{#if video.plan.style_bible}<div><dt>Look and feel</dt><dd>{video.plan.style_bible}</dd></div>{/if}
			{#if video.plan.description}<div><dt>Words for YouTube</dt><dd>{video.plan.description}</dd></div>{/if}
			{#if video.plan.tags?.length}
				<div><dt>Labels</dt><dd class="row">
					{#each video.plan.tags as tag, index (index)}<Badge mark="none">{tag}</Badge>{/each}
				</dd></div>
			{/if}
			{#if video.plan.thumbnail_prompt}<div><dt>Thumbnail idea</dt><dd>{video.plan.thumbnail_prompt}</dd></div>{/if}
		</dl>
		{#if cast.length}
			<div>
				<h3>Who speaks</h3>
				<ul class="cast">
					{#each cast as member, index (index)}
						<li><strong>{member.name}</strong>{member.voice ? ` — ${member.voice}` : ''}{member.look ? ` (${member.look})` : ''}{member.yours ? ' · your character' : ''}</li>
					{/each}
				</ul>
			</div>
		{/if}
		{#if scenes.length}
			<div class="scene-section">
				<div class="row-between">
					<h3>Scenes</h3>
					<p class="muted small">{scenes.length} {scenes.length === 1 ? 'scene' : 'scenes'}{#if !video.media_deleted_at} · start picture, end picture, clip{/if}</p>
				</div>
				<ol aria-label="Scenes">
					{#each scenes as scene, index (index)}
						{@const clip = clipsByIndex.get(index)}
						{@const names = (scene.asset_ids ?? []).map((id) => namesById.get(id)).filter(Boolean)}
						{@const narrator = narratedBy(scene, video.plan, assets, voicesFromGoogle)}
						{@const madeAgain = remade.includes(index)}
						<li class:madeAgain>
							<div class="scene">
								<span class="index" aria-label={`Scene ${index + 1}`}>{index + 1}</span>
								{#if clip}{@render media(clip, `scene ${index + 1}`)}{/if}
								<div class="scene-copy">
									<p>{scene.prompt ?? ''} {#if madeAgain}<strong class="remade">Made again once</strong>{/if}</p>
									{#if scene.seconds}<p class="muted small">{scene.seconds} seconds</p>{/if}
									{#if clip && !clip.storage_key && !video.media_deleted_at}
										<p class="muted small">{clip.file ? 'Flagged for a remake — the earlier version is shown' : clipWasFlagged(video, clip) ? 'Flagged for a remake' : 'Clip still to make'}</p>
									{/if}
									{#if scene.narration}<p class="muted small">Says: “{scene.narration}”</p>{/if}
									{#if names.length}<p class="muted small">With: {names.join(', ')}</p>{/if}
									{#if narrator}<p class="muted small">Narrated by {narrator}</p>{/if}
									{#each scene.lines ?? [] as line, lineIndex (lineIndex)}<p class="muted small">{saidLine(line)}</p>{/each}
								</div>
							</div>
							{@render clipPlayer(clip)}
						</li>
					{/each}
				</ol>
			</div>
		{:else if video.clips.length}
			<div class="scene-section">
				<h3>Clips</h3>
				<ol aria-label="Clips">
					{#each video.clips as clip (clip.id)}
						<li>
							<div class="scene">
								<span class="index">{clip.index + 1}</span>
								{@render media(clip, `clip ${clip.index + 1}`)}
								<p>Clip {clip.index + 1} · {clip.seconds} seconds</p>
							</div>
							{@render clipPlayer(clip)}
						</li>
					{/each}
				</ol>
			</div>
		{/if}
	{:else}
		<p class="muted">No plan yet. The plan is written as the first step.</p>
	{/if}
</section>

<style>
	h2, h3, p, dd, dl { margin: 0; }
	h3 { font-size: var(--text-base); }
	.plan { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 20px; }
	dt { font-size: var(--text-xs); color: var(--ink-muted); }
	dd { overflow-wrap: anywhere; font-size: var(--text-sm); }
	dd.row { gap: 4px; }
	.cast { margin: 0; padding-left: 20px; font-size: var(--text-sm); }
	.scene-section { padding-top: 12px; border-top: 1px solid var(--line-soft); }
	ol { margin: 8px 0 0; padding: 0; list-style: none; }
	ol li { padding: 8px 10px; border-radius: var(--radius-nav); }
	.scene { display: flex; gap: 10px; align-items: center; min-width: 0; }
	.index { display: grid; place-items: center; width: 24px; height: 24px; flex: none; background: var(--bg); border-radius: var(--radius-pill); font: 600 var(--text-2xs) var(--font-display); }
	.scene-copy { min-width: 0; overflow-wrap: anywhere; font-size: var(--text-sm); }
	.madeAgain { background: var(--row-note); }
	.remade { color: var(--busy-ink); font-size: var(--text-xs); white-space: nowrap; }
	.media { display: flex; flex: none; align-items: center; gap: 4px; color: var(--ink-muted); }
	.clip-toggle { display: grid; place-items: center; position: relative; border: 0; padding: 0; background: none; border-radius: var(--radius-control); cursor: pointer; }
	.clip-mark { position: absolute; display: grid; place-items: center; width: 24px; height: 24px; color: var(--surface); background: var(--media-overlay); border-radius: var(--radius-pill); }
	.clip-player { display: block; width: min(190px, 100%); aspect-ratio: 9/16; background: var(--ink); border-radius: var(--radius-control); margin: 10px auto 0; }
	@media (width < 550px) {
		.plan { grid-template-columns: 1fr; }
		.scene { flex-wrap: wrap; }
		.scene-copy { flex-basis: 100%; }
	}
	@media (pointer: coarse) { .clip-toggle { min-width: var(--h-lg); } }
</style>
