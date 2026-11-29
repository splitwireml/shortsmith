<script lang="ts">
	import Badge from './ui/Badge.svelte';
	import { IN_PROGRESS, statusLabel } from '$lib/status';
	import type { VideoStatus } from '$lib/types';

	let { status, youtubeId }: { status: string; youtubeId?: string | null } = $props();

	const practiceComplete = $derived(status === 'published' && youtubeId?.startsWith('practice-'));
	const tone = $derived(
		status === 'awaiting_approval' ? 'needs' :
		status === 'published' ? 'ok' :
		status === 'failed' ? 'bad' :
		IN_PROGRESS.includes(status as VideoStatus) ? 'busy' : 'neutral'
	);
</script>

<Badge {tone} mark={status === 'published' ? 'check' : status === 'failed' ? 'alert' : status === 'rejected' ? 'x' : 'dot'}>
	{practiceComplete ? 'Practice complete' : statusLabel(status)}
</Badge>
