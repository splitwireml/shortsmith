<script lang="ts">
	import type { SystemCheck } from '$lib/types';
	import Icon from './ui/Icon.svelte';

	let { checks }: { checks: SystemCheck[] } = $props();

	const keyChecks = ['gemini', 'openrouter', 'sunra', 'openai', 'openai_compatible'];
	const labels: Record<string, string> = {
		gemini: 'Key for making videos',
		youtube: 'YouTube connection',
		ffmpeg: 'Clip-joining tool',
		disk: 'Space on this laptop',
		openrouter: 'OpenRouter key',
		sunra: 'Sunra key',
		openai: 'OpenAI key',
		openai_compatible: 'Your own server'
	};
</script>

<ul>
	{#each checks as check (check.name)}
		<li>
			<span class={['mark', { problem: !check.ok }]}>
				<Icon name={check.ok ? 'check' : 'alert'} size={12} weight={2.5} />
			</span>
			<div>
				<strong>{labels[check.name] ?? check.name}</strong>
				<span class="sr-only"> — {check.ok ? 'Working' : 'Needs attention'}</span>
				<p class="muted">{check.message}</p>
				{#if !check.ok && keyChecks.includes(check.name)}
					<a href="/settings?highlight=api-keys">Go to API keys</a>
				{/if}
			</div>
		</li>
	{/each}
</ul>

<style>
	ul { display: grid; gap: 12px; list-style: none; padding: 0; margin: 0; font-size: var(--text-xs); }
	li { display: flex; gap: 8px; align-items: flex-start; }
	li p { margin: 0; }
	.mark { display: grid; flex: none; place-items: center; width: 18px; height: 18px; border-radius: var(--radius-pill); background: var(--ok-bg); color: var(--ok-ink); }
	.problem { background: var(--bad-bg); color: var(--bad-ink); }
</style>
