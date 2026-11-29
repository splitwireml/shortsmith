<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { IconName } from '$lib/icons';
	import Icon from './Icon.svelte';

	type Props = {
		variant?: 'primary' | 'secondary' | 'danger' | 'link';
		size?: 'lg' | 'md' | 'sm' | 'xs';
		href?: string;
		icon?: IconName;
		disabled?: boolean;
		type?: 'button' | 'submit' | 'reset';
		onclick?: (event: MouseEvent) => void;
		children?: Snippet;
		id?: string;
		class?: string;
		'aria-label'?: string;
		'aria-disabled'?: boolean;
		'data-dialog-focus'?: boolean;
	};

	let {
		variant = 'secondary', size = 'md', href, icon, disabled = false, type = 'button',
		onclick, children, class: extraClass, 'aria-disabled': ariaDisabled, ...attributes
	}: Props = $props();

	const classes = $derived([
		variant === 'link' ? 'linklike' : 'btn',
		variant === 'primary' || variant === 'danger' ? `btn-${variant}` : '',
		size === 'sm' ? 'btn-small' : `btn-${size}`,
		extraClass
	]);
</script>

{#snippet content()}
	{#if icon}<Icon name={icon} size={16} weight={icon === 'plus' ? 2.2 : 1.8} />{/if}
	{@render children?.()}
{/snippet}

{#if href !== undefined}
	<a
		{...attributes}
		class={classes}
		href={disabled ? undefined : href}
		role={disabled ? 'link' : undefined}
		aria-disabled={disabled || ariaDisabled || undefined}
		onclick={disabled ? undefined : onclick}
	>{@render content()}</a>
{:else}
	<button {...attributes} class={classes} {type} {disabled} aria-disabled={ariaDisabled} {onclick}>{@render content()}</button>
{/if}
