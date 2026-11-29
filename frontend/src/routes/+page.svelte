<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import { approvedMessage } from '$lib/approval';
	import InProgressRow from '$lib/components/InProgressRow.svelte';
	import MonthSpend from '$lib/components/MonthSpend.svelte';
	import NeedsYouCard from '$lib/components/NeedsYouCard.svelte';
	import SystemChecks from '$lib/components/SystemChecks.svelte';
	import Button from '$lib/components/ui/Button.svelte';
	import Notice from '$lib/components/ui/Notice.svelte';
	import PageHeader from '$lib/components/ui/PageHeader.svelte';
	import { practiceState } from '$lib/practice.svelte';
	import { refreshShell } from '$lib/shell.svelte';
	import { videoRows } from '$lib/videoRows';
	import type { Clip, CostsSummary, Pipeline, StatusResponse, Video, VideoDetail } from '$lib/types';

	let status = $state.raw<StatusResponse | null>(null);
	let checked = $state(false);
	let videos = $state.raw<Video[]>([]);
	let pipelines = $state.raw<Pipeline[]>([]);
	let summary = $state.raw<CostsSummary | null>(null);
	let clips = $state.raw<Record<number, Clip[]>>({});
	let loading = $state(true);
	let error = $state('');
	let notice = $state('');
	let actionError = $state('');
	let busy = $state<Record<number, 'approve' | 'reject'>>({});
	let loadVersion = 0;
	let spendingPending = false;
	let needsHeading: HTMLHeadingElement;

	const rows = $derived(videoRows(videos, pipelines, summary?.by_video ?? [], []));
	const needsYou = $derived(rows.filter((row) => row.group === 'needs-you'));
	const inProgress = $derived(rows.filter((row) => row.group === 'being-made'));
	const homeLede = $derived([
		needsYou.length && `${needsYou.length} video${needsYou.length === 1 ? ' is' : 's are'} waiting for your OK.`,
		inProgress.length && `${inProgress.length}${needsYou.length ? ' more' : inProgress.length === 1 ? ' video' : ' videos'} ${inProgress.length === 1 ? 'is' : 'are'} being made.`
	].filter(Boolean).join(' '));
	const problems = $derived(status?.checks.filter((check) => !check.ok).length);

	async function loadHealth() {
		try {
			status = await api.get<StatusResponse>('/status');
		} catch {
			status = null;
		} finally {
			checked = true;
		}
	}

	function loadRecipes() {
		void api.get<Pipeline[]>('/pipelines').then((items) => (pipelines = items)).catch(() => {});
	}

	async function loadSpending() {
		if (spendingPending) return;
		spendingPending = true;
		try {
			summary = await api.get<CostsSummary>('/costs/summary?start=2000-01-01');
		} catch {
			// Keep the last figure while the server is briefly unavailable.
		} finally {
			spendingPending = false;
		}
	}

	async function loadVideos(silent = false) {
		const version = ++loadVersion;
		if (!silent) loading = true;
		try {
			const nextVideos = await api.get<Video[]>('/videos');
			if (version !== loadVersion) return;
			videos = nextVideos;
			error = '';
			const making = nextVideos.filter((video) => video.status === 'generating');
			void Promise.all(making.map(async ({ id }) => {
				const detail = await api.get<VideoDetail>(`/videos/${id}`).catch(() => null);
				return [id, detail?.clips ?? clips[id] ?? []] as const;
			})).then((entries) => {
				if (version === loadVersion) clips = Object.fromEntries(entries);
			});
		} catch (caught) {
			if (version === loadVersion && (!silent || !videos.length)) {
				error = caught instanceof Error ? caught.message
					: 'Shortsmith could not be reached. Check that the app is still running, then try again.';
			}
		} finally {
			if (version === loadVersion) loading = false;
		}
	}

	function load() {
		void loadHealth();
		loadRecipes();
		void loadSpending();
		void loadVideos();
	}

	async function decide(video: Video, action: 'approve' | 'reject', reason = '') {
		if (busy[video.id]) return;
		const focusedCard = document.activeElement?.closest('#needs-you article');
		busy[video.id] = action;
		actionError = notice = '';
		const done = action === 'approve' ? approvedMessage(video, practiceState.on)
			: 'Rejected. It will not be published.';
		try {
			const updated = await api.post<Video>(`/videos/${video.id}/${action}`,
				action === 'reject' ? { reason: reason.trim() || undefined } : undefined);
			if (focusedCard && (document.activeElement === document.body || focusedCard.contains(document.activeElement))) {
				needsHeading?.focus();
			}
			videos = videos.map((item) => item.id === video.id ? updated : item);
			notice = done;
			void refreshShell();
			await loadVideos(true);
		} catch (caught) {
			actionError = caught instanceof Error ? caught.message : 'That could not be done just now. Try again.';
		} finally {
			delete busy[video.id];
		}
	}

	onMount(() => {
		load();
		const timer = setInterval(() => { void loadVideos(true); void loadSpending(); }, 5000);
		return () => clearInterval(timer);
	});
</script>

<div class="container home">
	<PageHeader title="Home" lede={!loading && homeLede ? homeLede : 'Check what needs your attention.'}>
		{#snippet actions()}
			{#if checked}
				<a class="health" href="#system-check">
					<span class:bad={problems !== 0} aria-hidden="true"></span>
					{problems === undefined ? 'Checks unavailable' : problems === 0 ? 'Everything is working'
						: `${problems} thing${problems === 1 ? '' : 's'} need${problems === 1 ? 's' : ''} attention`}
				</a>
			{/if}
		{/snippet}
	</PageHeader>

	{#if status && !status.onboarding_done}
		<section class="card">
			<h2>New here? Finish setting up</h2>
			<p>The setup guide checks everything works, connects YouTube, makes your first recipe and a practice video. You can skip any step.</p>
			<Button href="/setup">Open the setup guide</Button>
		</section>
	{/if}
	{#if loading}<p class="muted">Loading…</p>{/if}
	{#if error}
		<Notice tone="error">
			<p>{error}</p>
			<Button size="sm" onclick={load}>Try again</Button>
		</Notice>
	{/if}
	{#if notice}<Notice tone="ok">{notice}</Notice>{/if}
	{#if actionError}<Notice tone="error">{actionError}</Notice>{/if}

	<div class="columns">
		<div class="work">
			<section id="needs-you">
				<div class="row section-head">
					<h2 bind:this={needsHeading} tabindex="-1">Needs you</h2><span class="count needs">{needsYou.length}</span>
					{#if needsYou.length}<p class="hint muted small">Watch, then approve to publish or reject.</p>{/if}
				</div>
				{#if !loading && !error && !needsYou.length}
					<div class="card">Nothing is waiting for you. Finished videos that need your approval will appear here.</div>
				{/if}
				{#each needsYou as row (row.video.id)}
					<NeedsYouCard {row} busy={busy[row.video.id]}
						onapprove={() => void decide(row.video, 'approve')}
						onreject={(reason) => void decide(row.video, 'reject', reason)} />
				{/each}
			</section>

			<section id="in-progress">
				<div class="row section-head">
					<h2>Being made now</h2><span class="count being-made">{inProgress.length}</span>
				</div>
				{#if !loading && !error && !inProgress.length}
					<div class="card">No videos are being made right now.</div>
				{/if}
				{#each inProgress as row (row.video.id)}
					<InProgressRow {row} clips={clips[row.video.id]} />
				{/each}
			</section>
		</div>
		<aside>
			<div id="month-spend"><MonthSpend {summary} /></div>
			<section class="card" id="system-check">
				<h2>Is everything working?</h2>
				{#if status}
					<SystemChecks checks={status.checks} />
				{:else if checked}
					<p class="muted small">The checks could not be loaded just now.</p>
				{:else}
					<p class="muted small">Loading…</p>
				{/if}
			</section>
		</aside>
	</div>
</div>

<style>
	.home, .work { display: grid; gap: var(--gap-section); }
	.columns { display: grid; gap: var(--gap-section); align-items: start; }
	.work > section, aside { display: grid; gap: 12px; min-width: 0; }
	aside { gap: var(--gap-cards); }
	.section-head h2 { margin: 0; font-size: var(--text-h3); }
	.hint { margin: 0 0 0 auto; }
	.count { min-width: 22px; padding: 2px 7px; border-radius: var(--radius-pill); font-size: var(--text-2xs); font-weight: 700; text-align: center; }
	.needs { background: var(--needs-count-bg); color: var(--needs-count-ink); }
	.being-made { background: var(--busy-bg); color: var(--busy-ink); }
	.health { display: inline-flex; align-items: center; gap: 8px; padding: 0 14px; min-height: var(--h-sm); background: var(--surface); border: 1px solid var(--line-button); border-radius: var(--radius-pill); font-size: var(--text-sm); text-decoration: none; }
	.health:hover { background: var(--bg); }
	.health span { width: 8px; height: 8px; border-radius: var(--radius-pill); background: var(--ok-mark); }
	.health .bad { background: var(--bad-ink); }
	#system-check h2 { font: 600 var(--text-xs) var(--font-text); color: var(--ink-muted); margin-bottom: 14px; }
	#system-check p, .home > p { margin: 0; }
	@media (width > 860px) { .columns { grid-template-columns: minmax(0, 1fr) minmax(245px, 26%); } }
	@media (pointer: coarse) { .health { min-height: var(--h-lg); } }
</style>
