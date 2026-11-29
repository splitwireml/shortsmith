<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, ApiError } from '$lib/api';
	import { searchArticles, type Article } from '$lib/help/search';
	import { highlightElement } from '$lib/highlight';
	import { tick } from 'svelte';
	import Button from '../ui/Button.svelte';
	import Dialog from '../ui/Dialog.svelte';
	import Icon from '../ui/Icon.svelte';
	import Notice from '../ui/Notice.svelte';

	type Props = { open: boolean; onClose: () => void };
	let { open, onClose }: Props = $props();

	const FEW = 5;

	let articles = $state<Article[]>([]);
	let attempted = $state(false);
	let loading = $state(false);
	let loadError = $state('');
	let query = $state('');
	let showAll = $state(false);
	let openId = $state<string | null>(null);
	let question = $state('');
	let answer = $state('');
	let askError = $state('');
	let asking = $state(false);

	const currentPage = $derived(page.route.id ?? page.url.pathname);
	const results = $derived(searchArticles(articles, query, currentPage));
	const shown = $derived(showAll ? results : results.slice(0, FEW));

	async function showMore(event: MouseEvent) {
		const articleList = (event.currentTarget as HTMLButtonElement).closest('.articles');
		const firstNew = shown.length;
		showAll = true;
		await tick();
		articleList?.querySelectorAll<HTMLButtonElement>('h3 button')[firstNew]?.focus();
	}

	function preview(article: Article): string {
		const end = article.body.indexOf('. ');
		const first = end === -1 ? article.body : article.body.slice(0, end + 1);
		return first.length > 120 ? `${first.slice(0, 117)}…` : first;
	}

	function goToAsk() {
		document.getElementById('help-ask-section')?.scrollIntoView({ block: 'start' });
		document.getElementById('help-ask')?.focus({ preventScroll: true });
	}

	async function load() {
		attempted = true;
		loading = true;
		loadError = '';
		try {
			const data = await api.get<Article[] | { articles?: Article[] }>('/help/articles');
			articles = Array.isArray(data) ? data : (data.articles ?? []);
			if (!query) openId = shown[0]?.id ?? null;
			if (articles.length === 0) {
				loadError = 'Help pages are not available yet. Try again in a moment.';
			}
		} catch {
			loadError = 'Help pages could not be loaded just now. Try again in a moment.';
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (open && !attempted) void load();
	});

	async function showMe(article: Article) {
		if (!article.show_me) return;
		const { href, highlight } = article.show_me;
		onClose();
		await tick();
		// Already on a page this article covers and the thing is here:
		// light it up in place so unsaved words are not thrown away.
		if (article.pages.includes(currentPage) && document.getElementById(highlight)) {
			setTimeout(() => highlightElement(highlight), 60);
			return;
		}
		void goto(`${href}?highlight=${encodeURIComponent(highlight)}`);
	}

	async function ask() {
		const trimmed = question.trim();
		if (!trimmed || asking) return;
		asking = true;
		askError = '';
		answer = '';
		try {
			const reply = await api.post<{ answer?: string }>('/help/ask', {
				question: trimmed,
				page: currentPage
			});
			answer = reply.answer?.trim() ?? '';
			if (!answer) {
				askError = 'The assistant could not answer just now. Try searching the help pages above.';
			}
		} catch (caught) {
			// 409: the server says what to fix (a missing OpenRouter key).
			askError = caught instanceof ApiError && caught.status === 409
				? caught.message
				: 'The assistant could not answer just now. Try searching the help pages above.';
		} finally {
			asking = false;
		}
	}
</script>

<Dialog {open} title="Help" placement="right" onclose={onClose}>
	<div class="contents">
		<div class="search">
			<label for="help-search">Search the help pages</label>
			<div class="search-box">
				<Icon name="search" size={16} weight={2} />
				<input id="help-search" type="search" placeholder="Type a word, like budget or YouTube"
					bind:value={query} data-dialog-focus
					oninput={() => { showAll = false; openId = null; }} />
			</div>
			<p class="muted small">Help for the page you are on comes first. Press the ? key any time.</p>
		</div>

		{#if loading}
			<p class="muted small" role="status">Loading help…</p>
		{:else if loadError}
			<Notice tone="error">{loadError}</Notice>
			<div><Button size="sm" onclick={load}>Try again</Button></div>
		{:else if results.length === 0}
			<p>Nothing matches those words yet. Try a shorter word, or <button class="ask-link" onclick={goToAsk}>ask the assistant</button>.</p>
		{:else}
			<div class="articles">
				{#each shown as article (article.id)}
					<article>
						<h3><button class="title" aria-expanded={openId === article.id}
							onclick={() => (openId = openId === article.id ? null : article.id)}>{article.title}</button></h3>
						{#if openId === article.id}
							<p>{article.body}</p>
							{#if article.show_me}
								<div><Button size="xs" onclick={() => void showMe(article)}>Show me</Button></div>
							{/if}
						{:else}
							<p class="muted">{preview(article)}</p>
						{/if}
					</article>
				{/each}
				{#if !showAll && results.length > shown.length}
					<Button variant="link" onclick={showMore}>Show more ({results.length - shown.length} more)</Button>
				{/if}
			</div>
		{/if}

		<section class="ask" aria-labelledby="help-ask-section">
			<div>
				<h3 id="help-ask-section">Ask the assistant</h3>
				<p class="muted small">
					For anything search did not find. It answers from these help pages and how your app stands
					right now. Each question costs a few cents and appears under Money spent.
				</p>
			</div>
			<label for="help-ask">Your question</label>
			<textarea id="help-ask" bind:value={question} rows="3" placeholder="How do I …?"></textarea>
			<div><Button variant="primary" size="lg" disabled={asking || !question.trim()} onclick={ask}>
				{asking ? 'Asking…' : 'Ask the assistant'}
			</Button></div>
			{#if answer}<Notice tone="ok">{answer}</Notice>{/if}
			{#if askError}<Notice tone="error">{askError}</Notice>{/if}
		</section>
	</div>
</Dialog>

<style>
	.contents { display: grid; gap: 16px; }
	.search { display: grid; gap: 6px; }
	label { font-size: var(--text-sm); font-weight: 600; }
	.search-box { display: flex; align-items: center; gap: 8px; padding: 0 12px; border: 1px solid var(--line-control); border-radius: var(--radius-control); color: var(--ink-muted); }
	.search-box:has(input:focus-visible) { outline: var(--focus); outline-offset: 2px; }
	.search-box input { min-width: 0; min-height: var(--h-lg); padding-inline: 0; border: 0; background: transparent; }
	.search-box input:focus-visible { outline: 0; }
	p, h3 { margin: 0; }
	article { display: grid; gap: 6px; padding: 14px 0; border-top: 1px solid var(--line-soft); font-size: var(--text-sm); color: var(--ink-2); }
	article:last-of-type { border-bottom: 1px solid var(--line-soft); }
	article h3 { font: 600 var(--text-base)/1.4 var(--font-text); }
	.title, .ask-link { padding: 0; border: 0; background: transparent; text-align: left; font: inherit; color: var(--ink); cursor: pointer; }
	.ask-link { text-decoration: underline; }
	.articles > :global(.linklike) { margin-top: 10px; padding: 0 4px; }
	.ask { display: grid; gap: 10px; padding: 16px; border-radius: var(--radius-card); background: var(--bg); }
	.ask h3 { margin-bottom: 2px; }
	@media (pointer: coarse) { .title, .ask-link { min-height: var(--h-lg); } }
</style>
