<script lang="ts">
	import { timeAgo } from '$lib/format';
	import type { Lesson } from '$lib/types';
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';
	import Notice from './ui/Notice.svelte';
	import Switch from './ui/Switch.svelte';

	let { lesson, videoTitle, busy, error, ontoggle, ondelete }: {
		lesson: Lesson;
		videoTitle?: string;
		busy: boolean;
		error?: string;
		ontoggle: (next: boolean) => void;
		ondelete: () => void;
	} = $props();
</script>

<article class:inactive={!lesson.active}>
	<div class="copy">
		<p>“{lesson.text}”</p>
		<div class="row muted small">
			<Badge tone={lesson.source === 'you' ? 'neutral' : 'busy'}>
				{lesson.source === 'you' ? 'From your words' : 'From viewer numbers'}
			</Badge>
			<span>learned {timeAgo(lesson.created_at)}</span>
			{#if lesson.video_id !== null}
				<a href="/videos/{lesson.video_id}">{videoTitle || 'Open the video'}</a>
			{/if}
		</div>
	</div>
	<div class="row muted small actions">
		<span>{lesson.active ? 'In use' : 'Switched off'}</span>
		<Switch checked={lesson.active} {busy} size="sm" label={`Use lesson: ${lesson.text}`} onchange={ontoggle} />
		<Button size="xs" class="remove" icon="trash" aria-label={`Delete lesson: ${lesson.text}`} disabled={busy} onclick={ondelete} />
	</div>
	{#if error}<div class="action-error"><Notice tone="error">{error}</Notice></div>{/if}
</article>

<style>
	article { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 18px; padding-block: 16px; }
	.copy { flex: 1 1 320px; min-width: 0; overflow-wrap: anywhere; }
	p { margin: 0 0 6px; font-weight: 600; }
	.inactive p { color: var(--ink-muted); }
	a { color: inherit; }
	.actions :global(.remove) { color: var(--bad-ink); padding-inline: 9px; }
	.action-error { flex: 1 0 100%; }
</style>
