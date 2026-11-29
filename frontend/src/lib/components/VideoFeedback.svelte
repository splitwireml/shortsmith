<script lang="ts">
	import Button from './ui/Button.svelte';
	import ConfirmDialog from './ui/ConfirmDialog.svelte';
	import Field from './ui/Field.svelte';
	import Icon from './ui/Icon.svelte';

	let { rating = $bindable(), note = $bindable(), busy, onsave, ondelete }: {
		rating: number; note: string; busy: string; onsave: () => void; ondelete: () => void;
	} = $props();
	let confirming = $state(false);
</script>

<section class="card" id="video-feedback">
	<div class="row-between">
		<h2>What did you think?</h2>
		<div class="row">
			<button type="button" class={['btn btn-small', { active: rating === 1 }]}
				aria-pressed={rating === 1} disabled={!!busy} onclick={() => (rating = rating === 1 ? 0 : 1)}>
				<Icon name="thumb-up" size={16} /> Thumbs up
			</button>
			<button type="button" class={['btn btn-small', { active: rating === -1 }]}
				aria-pressed={rating === -1} disabled={!!busy} onclick={() => (rating = rating === -1 ? 0 : -1)}>
				<Icon name="thumb-down" size={16} /> Thumbs down
			</button>
		</div>
	</div>
	<Field label="A note in your own words (you may leave this empty)" inputId="input-feedback-note"
		hint="Your exact words become a lesson and are read when future videos from this recipe are planned."
		help="Your exact words become a lesson straight away and are read when future videos from this recipe are planned. Short and plain works best.">
		<textarea id="input-feedback-note" bind:value={note} disabled={!!busy} placeholder="e.g. Too slow to get going"></textarea>
	</Field>
	<div class="row-between">
		<Button variant="primary" size="lg" disabled={!!busy} onclick={onsave}>
			{busy === 'feedback' ? 'Saving…' : 'Save my feedback'}
		</Button>
		<Button variant="link" class="delete" size="lg" disabled={!!busy} onclick={() => (confirming = true)}>
			{busy === 'delete' ? 'Deleting…' : 'Delete this video'}
		</Button>
	</div>
</section>

<ConfirmDialog open={confirming} title="Delete this video and its files?"
	message="The record of money spent is kept." confirmLabel="Delete video" danger
	onclose={() => (confirming = false)} onconfirm={ondelete} />

<style>
	section { padding: 20px; }
	.row-between { align-items: center; }
	h2 { margin: 0; }
	textarea { max-width: none; }
	.active { --btn-bg: var(--ink); --btn-ink: var(--surface); --btn-border: var(--ink); --btn-hover: var(--ink-2); }
	section :global(.delete) { color: var(--bad-ink); }
</style>
