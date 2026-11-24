<script lang="ts">
	import { page } from '$app/state';
	import AssetWizard from '$lib/components/AssetWizard.svelte';

	const pipelineId = $derived(page.params.id ?? '');
	const assetId = $derived(page.params.assetId ?? '');
</script>

{#key `${pipelineId}-${assetId}`}
	<AssetWizard {pipelineId} {assetId} />
{/key}
