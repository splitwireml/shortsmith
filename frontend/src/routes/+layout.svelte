<script lang="ts">
	import { page } from '$app/state';
	import AppShell from '$lib/components/shell/AppShell.svelte';
	import { highlightElement } from '$lib/highlight';
	import type { Snippet } from 'svelte';
	import '../app.css';

	let { children }: { children: Snippet } = $props();

	$effect(() => {
		const highlight = page.url.searchParams.get('highlight');
		if (!highlight) return;
		const timer = setTimeout(() => highlightElement(highlight), 150);
		return () => clearTimeout(timer);
	});
</script>

<AppShell>{@render children()}</AppShell>
