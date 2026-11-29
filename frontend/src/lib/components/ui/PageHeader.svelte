<script lang="ts">
	import type { Snippet } from 'svelte';
	import Icon from './Icon.svelte';

	let {
		title, lede, breadcrumb, actions
	}: {
		title: string;
		lede?: string;
		breadcrumb?: { href: string; label: string; current?: string };
		actions?: Snippet;
	} = $props();
</script>

<header>
	{#if breadcrumb}
		<nav aria-label="Breadcrumb">
			<a href={breadcrumb.href}>{breadcrumb.label}</a><Icon name="chevron-right" size={14} />
			<span aria-current="page">{breadcrumb.current ?? title}</span>
		</nav>
	{/if}
	<div class="heading">
		<div>
			<h1>{title}</h1>
			{#if lede}<p class="lede">{lede}</p>{/if}
		</div>
		{#if actions}<div class="row">{@render actions()}</div>{/if}
	</div>
</header>

<style>
	.heading { display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: 12px 24px; }
	nav { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 8px; font-size: var(--text-xs); color: var(--ink-muted); }
	nav a { color: inherit; }
	nav a, nav span { overflow-wrap: anywhere; }
	h1, .lede { margin: 0; }
	.lede { margin-top: 6px; }
	@media (width <= 860px) { h1, .lede { overflow-wrap: anywhere; } }
</style>
