<script lang="ts">
	import { page } from '$app/state';
	import AssetEditor from '$lib/components/AssetEditor.svelte';

	const pipelineId = $derived(page.params.id ?? '');
	const assetId = $derived(page.params.assetId ?? '');
</script>

{#key `${pipelineId}-${assetId}`}
	<AssetEditor {pipelineId} {assetId} />
{/key}
