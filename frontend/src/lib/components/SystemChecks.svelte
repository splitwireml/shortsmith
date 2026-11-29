<script lang="ts">
	import type { SystemCheck } from '$lib/types';

	let { checks }: { checks: SystemCheck[] } = $props();

	const keyChecks = ['gemini', 'openrouter', 'sunra', 'openai'];

	const labels: Record<string, string> = {
		gemini: 'Key for making videos',
		youtube: 'YouTube connection',
		ffmpeg: 'Clip-joining tool',
		disk: 'Space on this laptop',
		openrouter: 'OpenRouter key',
		sunra: 'Sunra key',
		openai: 'OpenAI key'
	};
</script>

<div class="stack">
	{#each checks as check (check.name)}
		<p class="check-row">
			<span class="badge {check.ok ? 'badge-ok' : 'badge-bad'}">
				{check.ok ? '✓ Working' : 'Needs attention'}
			</span>
			<span>
				<strong>{labels[check.name] ?? check.name}.</strong> {check.message}
				{#if !check.ok && keyChecks.includes(check.name)}
					<br />
					<a href="/settings?highlight=api-keys">Go to API keys</a>
				{/if}
			</span>
		</p>
	{/each}
</div>

<style>
	.check-row {
		display: flex;
		gap: 0.7rem;
		align-items: flex-start;
		margin: 0;
	}
</style>
