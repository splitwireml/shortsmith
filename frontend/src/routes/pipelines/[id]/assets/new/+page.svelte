<script lang="ts">
	import { page } from '$app/state';
	import AssetEditor from '$lib/components/AssetEditor.svelte';
	import type { AssetKind } from '$lib/types';

	const pipelineId = $derived(page.params.id ?? '');
	const kind = $derived<AssetKind>(
		page.url.searchParams.get('kind') === 'environment' ? 'environment' : 'character'
	);
</script>

{#key `${pipelineId}-${kind}`}
	<AssetEditor {pipelineId} initialKind={kind} />
{/key}
