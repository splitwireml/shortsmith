<script lang="ts">
	import { afterNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, tick } from 'svelte';
	import { api } from '$lib/api';
	import { approvedMessage } from '$lib/approval';
	import StatusBadge from '$lib/components/StatusBadge.svelte';
	import VideoCosts from '$lib/components/VideoCosts.svelte';
	import VideoDecision from '$lib/components/VideoDecision.svelte';
	import VideoFeedback from '$lib/components/VideoFeedback.svelte';
	import VideoLessons from '$lib/components/VideoLessons.svelte';
	import VideoNumbers from '$lib/components/VideoNumbers.svelte';
	import VideoPlan from '$lib/components/VideoPlan.svelte';
	import VideoReview from '$lib/components/VideoReview.svelte';
	import VideoStopped from '$lib/components/VideoStopped.svelte';
	import Badge from '$lib/components/ui/Badge.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import KeyValueList from '$lib/components/ui/KeyValueList.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import StepTrack from '$lib/components/ui/StepTrack.svelte';
	import Tabs from '$lib/components/ui/Tabs.svelte';
	import Thumb from '$lib/components/ui/Thumb.svelte';
	import { plainDate, timeAgo } from '$lib/format';
	import { highlightElement } from '$lib/highlight';
	import { practiceState, readPracticeSettings } from '$lib/practice.svelte';
	import { refreshShell } from '$lib/shell.svelte';
	import { statusExplanation } from '$lib/status';
	import type { InsightsResponse, Lesson, Pipeline, VideoDetail } from '$lib/types';
	import { videoCostTotals, videoThumbnail } from '$lib/videoRows';
	import { canPublishAsIs, remadeScenes, showVideoPlayer, videoSteps } from '$lib/videoSteps';
	import { isOnYoutube, pickTab, tabForHighlight, videoTabs } from '$lib/videoTabs';
	import { videoFacts } from '$lib/viewerNumbers';

	const videoId = $derived(page.params.id ?? '');
	let video = $state.raw<VideoDetail | null>(null);
	let recipe = $state.raw<Pipeline | null>(null);
	let lessons = $state.raw<Lesson[]>([]);
	let voicesFromGoogle = $state(false);
	let loading = $state(true);
	let loadError = $state('');
	let notice = $state('');
	let actionError = $state('');
	let busy = $state('');
	let rejectReason = $state('');
	let rating = $state(0);
	let feedbackNote = $state('');
	let playerFailed = $state(false);
	let attempt = $state(0);
	let loadVersion = 0, loadedId = '', lessonsRequested = false;
	const tabs = $derived(video ? videoTabs(video) : []);
	const selected = $derived(pickTab(tabs, page.url.searchParams.get('tab') ??
		tabForHighlight(page.url.searchParams.get('highlight') ?? '')));
	const track = $derived(video && video.status !== 'published' ? videoSteps(video) : null);
	const onYoutube = $derived(video ? isOnYoutube(video) : false);
	const practiceUpload = $derived(video?.youtube_id?.startsWith('practice-') ?? false);
	const finishesAsPractice = $derived(!!video?.practice || practiceState.on);
	const remade = $derived(video ? remadeScenes(video) : []);
	const costs = $derived(videoCostTotals(video?.cost_events ?? []));
	const facts = $derived(video ? videoFacts(video, costs.total) : []);
	async function load(id: string) {
		const version = ++loadVersion;
		try {
			const next = await api.get<VideoDetail>(`/videos/${id}`);
			if (version !== loadVersion || id !== videoId) return;
			const first = !video;
			if (first) rating = next.rating;
			video = next;
			loadError = '';
			if (first) {
				void api.get<Pipeline>(`/pipelines/${next.pipeline_id}`).then((value) => {
					if (id === videoId) recipe = value;
				}).catch(() => {});
				const target = page.url.searchParams.get('highlight');
				if (target) {
					await tick();
					if (id === videoId && page.url.searchParams.get('highlight') === target) highlightElement(target);
				}
			}
			if (isOnYoutube(next) && !lessonsRequested) {
				lessonsRequested = true;
				void api.get<InsightsResponse>(`/insights?pipeline_id=${next.pipeline_id}`).then((response) => {
					if (id === videoId) lessons = response.lessons.filter((lesson) => lesson.video_id === next.id);
				}).catch(() => {});
			}
		} catch (caught) {
			if (id === videoId && version === loadVersion && !video) {
				loadError = caught instanceof Error ? caught.message : 'This video could not be loaded. Try again.';
			}
		} finally {
			if (id === videoId && version === loadVersion) loading = false;
		}
	}
	afterNavigate(() => {
		const id = videoId;
		if (!id || loadedId === id) return;
		loadedId = id;
		video = recipe = null;
		lessons = [];
		playerFailed = voicesFromGoogle = lessonsRequested = false;
		attempt = rating = 0;
		rejectReason = feedbackNote = notice = actionError = loadError = busy = '';
		loading = true;
		void readPracticeSettings().then((settings) => {
			if (id === videoId) voicesFromGoogle = (settings.voice_provider ?? 'google') === 'google';
		}).catch(() => {});
		void load(id);
	});
	onMount(() => {
		const timer = setInterval(() => { if (videoId) void load(videoId); }, 5000);
		return () => { clearInterval(timer); loadVersion++; };
	});
	function selectTab(id: string) {
		const url = new URL(page.url);
		url.searchParams.set('tab', id);
		url.searchParams.delete('highlight');
		void goto(url, { replaceState: true, noScroll: true, keepFocus: true });
	}
	async function act(action: string, message = '', body?: object) {
		const id = videoId;
		if (busy || video?.id !== Number(id)) return;
		busy = action;
		actionError = notice = '';
		try {
			if (action === 'delete') await api.del(`/videos/${id}`);
			else await api.post(`/videos/${id}/${action}`, body);
			if (['approve', 'reject', 'publish-as-is', 'delete'].includes(action)) void refreshShell();
			if (id !== videoId) return;
			if (action === 'delete') { await goto('/videos'); return; }
			if (action === 'retry') { playerFailed = false; attempt++; }
			if (action === 'feedback') feedbackNote = '';
			notice = message;
			await load(id);
		} catch (caught) {
			if (id !== videoId) return;
			actionError = caught instanceof Error ? caught.message : action === 'delete'
				? 'The video could not be deleted. Try again.' : 'That could not be done just now. Try again.';
		} finally {
			if (id === videoId) busy = '';
		}
	}
</script>

<div class="container detail">
	<PageHeader title={video?.title || 'A new video'} breadcrumb={{ href: '/videos', label: 'Videos' }}>
		{#snippet actions()}
			{#if video}<StatusBadge status={video.status} youtubeId={video.youtube_id} />{/if}
		{/snippet}
	</PageHeader>
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if loadError}
		<Notice tone="error"><p>{loadError}</p><Button href="/videos" size="sm">Back to all videos</Button></Notice>
	{/if}
	{#if notice}<Notice tone="ok">{notice}</Notice>{/if}
	{#if actionError}<Notice tone="error">{actionError}</Notice>{/if}
	{#if video}
		<p class="meta muted small">
			{#if recipe}From the recipe <a href="/pipelines/{video.pipeline_id}">{recipe.name}</a> · {/if}
			{video.published_at ? `published ${timeAgo(video.published_at)}` : `started ${timeAgo(video.created_at)}`}
			{#if onYoutube} · <a href="https://www.youtube.com/shorts/{video.youtube_id}" target="_blank" rel="noreferrer">Watch it on YouTube</a>{/if}
			{#if video.is_test} <Badge tone="needs">Test video</Badge>{/if}
		</p>
		{#if track}<StepTrack steps={track} currentTone={video.status === 'awaiting_approval' ? 'needs' : undefined} />{/if}
		{#if video.practice}
			<Notice tone="warn"><strong>This is a practice video.</strong> Its clips and its start and end pictures are plain coloured stand-ins, not real footage, and it will never be uploaded to YouTube. To make real videos, turn practice mode off in <a href="/settings">Settings</a>.</Notice>
		{/if}
		{#if practiceUpload}
			<Notice>Practice complete. Nothing was uploaded to YouTube.</Notice>
		{:else if video.status !== 'awaiting_approval' && !onYoutube}
			<p class="muted">{finishesAsPractice && (video.status === 'approved' || video.status === 'publishing')
				? 'Approved. This finishes without uploading to YouTube.' : video.status === 'published'
					? 'This video is marked published, but there is no YouTube link.' : statusExplanation(video.status)}</p>
		{/if}
		<div class="columns">
			<div class="media stack" id="video-player">
				{#if video.media_deleted_at}
					<section class="card"><h2>Watch it</h2><p>The video files were cleaned up on {plainDate(video.media_deleted_at)} to save space. The written record below is still here.</p></section>
				{:else if showVideoPlayer(video) && !playerFailed}
					<div class="video-frame">
						{#if !onYoutube}<span class="finished">Finished video</span>{/if}
						<!-- Generated Shorts do not have a caption track. -->
						<!-- svelte-ignore a11y_media_has_caption -->
						<video controls preload="metadata" aria-label="Finished video"
							src="/api/media/videos/{video.id}/final.mp4?v={attempt + video.review_rounds}"
							poster={videoThumbnail(video) ?? undefined} onerror={() => (playerFailed = true)}>Your browser cannot play this video here.</video>
					</div>
				{:else}
					<section class="card"><h2>Watch it</h2><p>{playerFailed ? 'The finished video file is not ready to watch yet.' : 'The finished video will appear here once the clips have been made and joined together.'}</p></section>
				{/if}
				{#if video.status === 'published'}<section class="card facts" aria-label="Video facts"><KeyValueList items={facts} /></section>{/if}
				{#if showVideoPlayer(video) && !playerFailed}
					<div class="card thumb">
						<Thumb src={videoThumbnail(video)} alt="Thumbnail for this video" width={45} ratio="9/16" />
						<div><strong>Thumbnail picture</strong><p class="muted small">What viewers see first.</p></div>
					</div>
				{/if}
			</div>
			<div class="panels">
				<Tabs items={tabs} {selected} onselect={selectTab} label="Video details">
					{#snippet children(tab)}
						{#if video}
							<div class="stack panel">
								{#if tab === 'decide'}
									<VideoDecision {video} {busy} bind:reason={rejectReason}
										onapprove={() => video && void act('approve', approvedMessage(video, practiceState.on))}
										onreject={() => void act('reject', 'Rejected. It will not be published.', { reason: rejectReason.trim() || undefined })} />
									<VideoReview {video} {remade} />
								{:else if tab === 'stopped'}
									<VideoStopped {video} {busy}
										onretry={() => void act('retry', 'Started again from where it stopped. Work already paid for has been kept.')}
										onpublish={() => video && canPublishAsIs(video) && void act('publish-as-is', finishesAsPractice
											? 'Joined and approved. This will finish without uploading to YouTube.' : 'Joined and approved. It will be published in a moment.')} />
								{:else if tab === 'viewer-numbers'}
									<VideoNumbers snapshots={video.snapshots} /><VideoLessons {lessons} recipeName={recipe?.name ?? ''} />
								{:else if tab === 'plan-and-scenes'}
									{#if tabs[0]?.id !== 'decide'}<VideoReview {video} {remade} />{/if}
									<VideoPlan {video} {remade} assets={recipe?.assets} {voicesFromGoogle} />
								{:else if tab === 'cost'}
									<VideoCosts {video} {costs} />
								{:else if tab === 'your-feedback'}
									<VideoFeedback bind:rating bind:note={feedbackNote} {busy}
										onsave={() => void act('feedback', feedbackNote.trim() ? 'Thank you. Your words have been kept as a lesson for future videos.' : 'Thank you. Your mark has been saved.', { rating, note: feedbackNote.trim() || undefined })}
										ondelete={() => void act('delete')} />
								{/if}
							</div>
						{/if}
					{/snippet}
				</Tabs>
			</div>
		</div>
	{/if}
</div>

<style>
	.detail, .columns { display: grid; gap: 16px; min-width: 0; }
	.panels, .media { min-width: 0; }
	.panel { padding-top: 14px; }
	.meta { margin-top: -10px; }
	p { margin-bottom: 0; }
	.meta a { color: var(--ink); }
	.media { width: min(100%, 320px); justify-self: center; }
	.video-frame { position: relative; }
	.video-frame video { display: block; width: 100%; aspect-ratio: 9/16; background: var(--ink); border-radius: var(--radius-card); }
	.finished { position: absolute; z-index: 1; top: 12px; left: 12px; pointer-events: none; padding: 2px 8px; border-radius: var(--radius-key); color: var(--surface); background: var(--media-overlay); font-size: var(--text-compact); font-weight: 600; }
	.thumb { display: flex; align-items: center; gap: 12px; padding: 10px; font-size: var(--text-sm); }
	.facts { padding: 8px 14px; }
	@media (width > 860px) { .columns { grid-template-columns: minmax(0, 25%) minmax(0, 1fr); gap: var(--gap-section); align-items: start; } }
</style>
