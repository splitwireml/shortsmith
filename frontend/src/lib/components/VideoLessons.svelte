<script lang="ts">
	import { timeAgo } from '$lib/format';
	import type { Lesson } from '$lib/types';
	import Badge from './ui/Badge.svelte';
	import Button from './ui/Button.svelte';

	let { lessons, recipeName }: { lessons: Lesson[]; recipeName: string } = $props();
</script>

{#if lessons.length}
	<section class="card">
		<div>
			<h2>What Shortsmith learned from this video</h2>
			{#each lessons as lesson (lesson.id)}
				<div class="lesson">
					<p>“{lesson.text}”</p>
					<div class="row">
						<Badge tone={lesson.source === 'you' ? 'neutral' : 'busy'}>
							{lesson.source === 'you' ? 'From your words' : 'From viewer numbers'}
						</Badge>
						<span class="muted small">
							learned {timeAgo(lesson.created_at)}
							{#if !lesson.active} · not in use
							{:else if recipeName} · read when the next {recipeName} video is planned
							{/if}
						</span>
					</div>
				</div>
			{/each}
		</div>
		<Button href="/insights" size="sm">See all lessons</Button>
	</section>
{/if}

<style>
	section { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px 24px; }
	section > div { min-width: 0; overflow-wrap: anywhere; }
	h2 { color: var(--ink-muted); font: 600 var(--text-xs) var(--font-text); }
	p { margin: 0 0 4px; font-weight: 600; }
	.lesson + .lesson { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--line-soft); }
</style>
