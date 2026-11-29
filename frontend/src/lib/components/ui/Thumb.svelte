<script lang="ts">
	import Icon from './Icon.svelte';

	let {
		src, alt, ratio, width, play = false, duration
	}: {
		src?: string | null;
		alt: string;
		ratio: '9/16' | '3/4' | '4/3';
		width: number | string;
		play?: boolean;
		duration?: string;
	} = $props();

	let failedSrc = $state<string | null>(null);
	const shown = $derived(src && src !== failedSrc);
</script>

<span class="thumb" style:--width={typeof width === 'number' ? `${width}px` : width} style:--ratio={ratio}>
	{#if src && shown}
		{#key src}
			<img src={src} {alt} onload={() => (failedSrc = null)} onerror={(event) => (failedSrc = event.currentTarget.getAttribute('src'))} />
		{/key}
	{:else if alt}
		<span role="img" aria-label={alt}></span>
	{/if}
	{#if play}<span class="play"><Icon name="play" size={13} /></span>{/if}
	{#if duration}<span class="duration">{duration}</span>{/if}
</span>

<style>
	.thumb {
		position: relative;
		display: inline-grid;
		place-items: center;
		flex: none;
		width: var(--width);
		max-width: 100%;
		aspect-ratio: var(--ratio);
		overflow: hidden;
		background: var(--track);
		border-radius: var(--radius-control);
	}
	img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
	.play, .duration { position: absolute; color: var(--surface); background: var(--media-overlay); }
	.play { display: grid; place-items: center; width: var(--h-xs); max-width: 85%; aspect-ratio: 1; border-radius: var(--radius-pill); }
	.duration { bottom: 6px; right: 6px; padding: 1px 6px; font-size: var(--text-duration); font-weight: 600; border-radius: var(--radius-key); }
</style>
