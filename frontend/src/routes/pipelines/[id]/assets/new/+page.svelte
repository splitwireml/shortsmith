<script lang="ts">
	import { page } from '$app/state';
	import AssetWizard from '$lib/components/AssetWizard.svelte';
	import type { AssetKind } from '$lib/types';

	const pipelineId = $derived(page.params.id ?? '');
	const kind = $derived<AssetKind>(
		page.url.searchParams.get('kind') === 'environment' ? 'environment' : 'character'
	);
	// "Add another" from the Done card carries a fresh marker, so the
	// same recipe and kind still starts a brand-new wizard.
	const fresh = $derived(page.url.searchParams.get('fresh') ?? '');
</script>

{#key `${pipelineId}-${kind}-${fresh}`}
	<AssetWizard {pipelineId} initialKind={kind} />
{/key}
