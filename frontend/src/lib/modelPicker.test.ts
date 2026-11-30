import { describe, expect, it } from 'vitest';
import {
	confirmEntry,
	filterRows,
	listEntry,
	makerCounts,
	priceWords,
	sortRows,
	startChips
} from './modelPicker';
import type { ModelRow } from './modelPicker';

// Contract: docs/15-model-picker.md, "The picker", "Model lists" (the row shape) and
// Manager decisions 22, 26, 30 and 32. lib/modelPicker.ts exports:
//
//   type Ability = 'thinks' | 'reads_pictures' | 'watches_video'
//                | 'start_picture' | 'reference_pictures' | 'vertical'
//   type Kind = 'text' | 'image' | 'video' | 'speech'          (GET /api/models kinds)
//   type ConfirmUnit = 'per_1m_tokens' | 'per_image' | 'per_second' | 'per_minute'
//   type ModelRow = one row of GET /api/models (id, name, maker, maker_name, created,
//                   context, abilities, price_text, rates, confirm, shuts_down, note)
//   type ModelPrice = { rates, name, price_text, source: 'list' | 'you' }
//
//   filterRows(rows, { query?, chips?, maker? }): ModelRow[]
//       every query word (any case) in id, name, maker or maker_name; every chip on;
//       maker '' or left out means all makers. Keeps the rows' order.
//   makerCounts(rows): { maker: string; name: string; count: number }[]
//       { maker: '', name: 'All makers', count: total } first, then makers by count,
//       ties by name.
//   sortRows(rows, 'cheapest' | 'newest' | 'name'): ModelRow[]   (a new array)
//   priceWords(row, kind, provider): { amount: string; unit: string }
//   confirmEntry(unit, prices, name): ModelPrice
//       prices is [in, out] for per_1m_tokens, else [one figure]; source 'you'; its
//       price_text is the confirmed figure in the list's words (amount, a space, unit).
//   listEntry(row): ModelPrice        (a row with rates; source 'list')
//   startChips(slot, rows): Ability[] (the "Show only" chips that start on)
//
// Money reads like the server's rows.words: cents, or up to four places for a small
// price ($2.00, $0.42, $0.042). A span of rates uses an en dash ($0.05–$0.10).

function row(
	id: string,
	name: string,
	maker: string,
	maker_name: string,
	fields: Partial<ModelRow> = {}
): ModelRow {
	return {
		id,
		name,
		maker,
		maker_name,
		created: null,
		context: null,
		abilities: [],
		price_text: '',
		rates: null,
		confirm: null,
		shuts_down: null,
		note: null,
		...fields
	};
}

const ids = (rows: ModelRow[]) => rows.map((r) => r.id);

// An OpenRouter text list, out of any order on purpose.
const sonnet = row('anthropic/claude-sonnet-5.5', 'Claude Sonnet 5.5', 'anthropic', 'Anthropic', {
	created: 1788000000,
	context: 1000000,
	abilities: ['thinks', 'reads_pictures'],
	rates: { input_per_1m: 2, output_per_1m: 10 }
});
const argon = row('google/gemini-4-argon', 'Gemini 4 Argon', 'google', 'Google', {
	created: 1785000000,
	abilities: ['thinks', 'reads_pictures', 'watches_video'],
	rates: { input_per_1m: 4, output_per_1m: 20 }
});
const mystery = row('acme/mystery', 'Mystery', 'acme', 'Acme', {
	created: 1792000000,
	confirm: { unit: 'per_1m_tokens', suggested: null }
});
const luna = row('openai/gpt-6-luna', 'GPT-6 Luna', 'openai', 'OpenAI', {
	abilities: ['thinks'],
	rates: { input_per_1m: 0.1, output_per_1m: 0.5 }
});
// The maker's name differs from its key: only "xAI" holds "xai".
const grok = row('x-ai/grok-5', 'Grok 5', 'x-ai', 'xAI', {
	created: 1785000000,
	abilities: ['reads_pictures'],
	rates: { input_per_1m: 6, output_per_1m: 6 }
});
const haiku = row('anthropic/claude-haiku-5.5', 'Claude Haiku 5.5', 'anthropic', 'Anthropic', {
	created: 1791000000,
	abilities: ['thinks', 'reads_pictures'],
	rates: { input_per_1m: 0.1, output_per_1m: 0.5 }
});
const TEXT = [sonnet, argon, mystery, luna, grok, haiku];

describe('filterRows', () => {
	it('keeps every row, in order, with no query, chips or maker', () => {
		expect(ids(filterRows(TEXT, {}))).toEqual(ids(TEXT));
		expect(ids(filterRows(TEXT, { query: '   ', chips: [], maker: '' }))).toEqual(ids(TEXT));
	});

	it('needs every word of the search, in any case', () => {
		expect(ids(filterRows(TEXT, { query: 'CLAUDE haiku' }))).toEqual([haiku.id]);
	});

	it('lets each word match a different field: id, name, maker or maker name', () => {
		// "anthropic" is the maker, "5.5" is in the name.
		expect(ids(filterRows(TEXT, { query: 'anthropic 5.5' }))).toEqual([sonnet.id, haiku.id]);
		expect(ids(filterRows(TEXT, { query: 'claude-haiku' }))).toEqual([haiku.id]); // id only
		expect(ids(filterRows(TEXT, { query: 'xai' }))).toEqual([grok.id]); // maker name only
		expect(ids(filterRows(TEXT, { query: 'x-ai' }))).toEqual([grok.id]); // maker only
		expect(filterRows(TEXT, { query: 'claude nothing' })).toEqual([]);
	});

	it('needs every "Show only" chip that is on', () => {
		expect(ids(filterRows(TEXT, { chips: ['watches_video'] }))).toEqual([argon.id]);
		expect(ids(filterRows(TEXT, { chips: ['thinks'] }))).toEqual([
			sonnet.id,
			argon.id,
			luna.id,
			haiku.id
		]);
		expect(ids(filterRows(TEXT, { chips: ['thinks', 'reads_pictures'] }))).toEqual([
			sonnet.id,
			argon.id,
			haiku.id
		]);
	});

	it('narrows to one maker, together with search and chips', () => {
		expect(ids(filterRows(TEXT, { maker: 'anthropic' }))).toEqual([sonnet.id, haiku.id]);
		expect(ids(filterRows(TEXT, { maker: 'anthropic', query: 'sonnet' }))).toEqual([sonnet.id]);
		expect(filterRows(TEXT, { maker: 'anthropic', chips: ['watches_video'] })).toEqual([]);
	});
});

describe('makerCounts', () => {
	it('puts All makers first, then makers by count, ties by name', () => {
		expect(makerCounts(TEXT)).toEqual([
			{ maker: '', name: 'All makers', count: 6 },
			{ maker: 'anthropic', name: 'Anthropic', count: 2 },
			{ maker: 'acme', name: 'Acme', count: 1 },
			{ maker: 'google', name: 'Google', count: 1 },
			{ maker: 'openai', name: 'OpenAI', count: 1 },
			{ maker: 'x-ai', name: 'xAI', count: 1 }
		]);
	});

	it('counts only what search and chips leave (taken before the maker is chosen)', () => {
		expect(makerCounts(filterRows(TEXT, { query: 'claude' }))).toEqual([
			{ maker: '', name: 'All makers', count: 2 },
			{ maker: 'anthropic', name: 'Anthropic', count: 2 }
		]);
		expect(makerCounts(filterRows(TEXT, { chips: ['watches_video'] }))).toEqual([
			{ maker: '', name: 'All makers', count: 1 },
			{ maker: 'google', name: 'Google', count: 1 }
		]);
	});

	it('gives All makers 0 and nothing else for an empty list', () => {
		expect(makerCounts([])).toEqual([{ maker: '', name: 'All makers', count: 0 }]);
	});

	it('gives a row with no maker no menu entry (it belongs to All makers)', () => {
		// Your own server can list an id with no maker and no owned_by.
		const noMaker = row('llama-local', 'llama-local', '', '');
		expect(makerCounts([noMaker, haiku])).toEqual([
			{ maker: '', name: 'All makers', count: 2 },
			{ maker: 'anthropic', name: 'Anthropic', count: 1 }
		]);
	});
});

describe('sortRows', () => {
	it('Cheapest first goes by the highest rate a row lists; confirm rows last; ties by name', () => {
		// Grok is $6 in and out, so it beats Sonnet's $2 in / $10 out. Haiku and Luna both
		// top out at $0.50: Claude before GPT.
		expect(ids(sortRows(TEXT, 'cheapest'))).toEqual([
			haiku.id,
			luna.id,
			grok.id,
			sonnet.id,
			argon.id,
			mystery.id
		]);
	});

	it('Cheapest first counts every by-resolution figure', () => {
		const byResolution = row('kling/a', 'Clip A', 'kling', 'Kling', {
			rates: { per_second_by_resolution: { '720p': 0.07, '1080p': 0.3 } }
		});
		const flat = row('kling/b', 'Clip B', 'kling', 'Kling', { rates: { per_second: 0.2 } });
		const unpriced = row('kling/c', 'Clip C', 'kling', 'Kling', {
			confirm: { unit: 'per_second', suggested: 0.5 }
		});
		// A's top figure ($0.30) is dearer than B's $0.20, though A's 720p is cheaper.
		expect(ids(sortRows([unpriced, byResolution, flat], 'cheapest'))).toEqual([
			flat.id,
			byResolution.id,
			unpriced.id
		]);
	});

	it('Newest first goes by created, with no date last; ties by name', () => {
		// Argon and Grok share a date: Gemini before Grok.
		expect(ids(sortRows(TEXT, 'newest'))).toEqual([
			mystery.id,
			haiku.id,
			sonnet.id,
			argon.id,
			grok.id,
			luna.id
		]);
	});

	it('Name A to Z ignores case', () => {
		// "GPT" sorts between "Gemini" and "Grok", as a person reads it.
		expect(ids(sortRows(TEXT, 'name'))).toEqual([
			haiku.id,
			sonnet.id,
			argon.id,
			luna.id,
			grok.id,
			mystery.id
		]);
	});

	it('breaks a name tie by id', () => {
		const later = row('b/twin', 'Twin', 'b', 'B', { created: 5, rates: { per_image: 1 } });
		const earlier = row('a/twin', 'Twin', 'a', 'A', { created: 5, rates: { per_image: 1 } });
		for (const order of ['cheapest', 'newest', 'name'] as const) {
			expect(ids(sortRows([later, earlier], order))).toEqual(['a/twin', 'b/twin']);
		}
	});

	it('returns a new array and leaves the list as it was', () => {
		const before = ids(TEXT);
		sortRows(TEXT, 'name');
		expect(ids(TEXT)).toEqual(before);
	});
});

describe('priceWords', () => {
	it.each([
		[
			'token rates',
			'text',
			'openrouter',
			{ input_per_1m: 2, output_per_1m: 10 },
			{ amount: '$2.00 · $10.00', unit: 'in · out, per 1M tokens' }
		],
		['a clip a second', 'video', 'sunra', { per_second: 0.42 }, { amount: '$0.42', unit: 'per second' }],
		[
			'a clip by resolution, lowest to highest',
			'video',
			'openrouter',
			{ per_second_by_resolution: { '1080p': 0.1, '480p': 0.05, '720p': 0.07 } },
			{ amount: '$0.05–$0.10', unit: 'per second' }
		],
		['a picture', 'image', 'openai', { per_image: 0.042 }, { amount: '$0.042', unit: 'per picture' }],
		[
			'speech a second, shown a minute',
			'speech',
			'sunra',
			{ per_second: 0.0005 },
			{ amount: '$0.03', unit: 'per minute of speech' }
		],
		[
			'speech in tokens, shown per 1M tokens',
			'speech',
			'google',
			{ input_per_1m: 1, audio_output_per_1m: 18 },
			{ amount: '$1.00 · $18.00', unit: 'in · audio out, per 1M tokens' }
		],
		['free tokens', 'text', 'openai_compatible', { input_per_1m: 0, output_per_1m: 0 }, { amount: 'Free', unit: '' }],
		['a free clip', 'video', 'openrouter', { per_second: 0 }, { amount: 'Free', unit: '' }]
	] as const)('words %s', (_, kind, provider, rates, expected) => {
		expect(priceWords(row('m/x', 'X', 'm', 'M', { rates }), kind, provider)).toEqual(expected);
	});

	it("shows a confirm row's own text, labelling a Sunra range", () => {
		const range = row('kling/kling-v4', 'Kling v4', 'kling', 'Kling', {
			price_text: '$0.157-$0.627/sec',
			confirm: { unit: 'per_second', suggested: 0.627 }
		});
		expect(priceWords(range, 'video', 'sunra')).toEqual({
			amount: '$0.157-$0.627/sec',
			unit: "Sunra's range"
		});
	});

	it('shows other provider text as it is, with no range label', () => {
		const single = row('acme/pic', 'Pic', 'acme', 'Acme', {
			price_text: '$0.30 per request (up to 4 images)',
			confirm: { unit: 'per_image', suggested: 0.3 }
		});
		expect(priceWords(single, 'image', 'sunra')).toEqual({
			amount: '$0.30 per request (up to 4 images)',
			unit: ''
		});
		const tokens = row('acme/pic', 'Pic', 'acme', 'Acme', {
			price_text: '$0.30 in · $2.50 out per 1M tokens',
			confirm: { unit: 'per_image', suggested: null }
		});
		expect(priceWords(tokens, 'image', 'openrouter')).toEqual({
			amount: '$0.30 in · $2.50 out per 1M tokens',
			unit: ''
		});
	});

	it('says "Price not listed" for a confirm row with no text', () => {
		const sunraText = row('anthropic/claude-sonnet-5-5', 'Claude Sonnet 5.5', 'anthropic', 'Anthropic', {
			confirm: { unit: 'per_1m_tokens', suggested: null }
		});
		expect(priceWords(sunraText, 'text', 'sunra')).toEqual({ amount: 'Price not listed', unit: '' });
	});
});

describe('confirmEntry', () => {
	it('takes two numbers, in and out, per 1M tokens', () => {
		expect(confirmEntry('per_1m_tokens', [3, 15], 'Claude Sonnet 5.5')).toEqual({
			rates: { input_per_1m: 3, output_per_1m: 15 },
			name: 'Claude Sonnet 5.5',
			price_text: '$3.00 · $15.00 in · out, per 1M tokens',
			source: 'you'
		});
	});

	it('gives per_image a picture and per_second a second', () => {
		expect(confirmEntry('per_image', [0.3], 'Pic')).toEqual({
			rates: { per_image: 0.3 },
			name: 'Pic',
			price_text: '$0.30 per picture',
			source: 'you'
		});
		expect(confirmEntry('per_second', [0.627], 'Kling v4')).toEqual({
			rates: { per_second: 0.627 },
			name: 'Kling v4',
			price_text: '$0.627 per second',
			source: 'you'
		});
	});

	it('stores a price a minute of speech as per_second = x / 60', () => {
		const entry = confirmEntry('per_minute', [0.6], 'A voice');
		expect(Object.keys(entry.rates)).toEqual(['per_second']);
		expect(entry.rates.per_second).toBeCloseTo(0.01, 10);
		expect(entry).toMatchObject({
			name: 'A voice',
			price_text: '$0.60 per minute of speech',
			source: 'you'
		});
	});

	it("takes 0 for your own server, which reads Free (an exact id is its own name)", () => {
		expect(confirmEntry('per_1m_tokens', [0, 0], 'llama-4-scout')).toEqual({
			rates: { input_per_1m: 0, output_per_1m: 0 },
			name: 'llama-4-scout',
			price_text: 'Free',
			source: 'you'
		});
	});
});

describe('listEntry', () => {
	it("copies a list row's rates, name and price text, as from the list", () => {
		const clip = row('google/veo-4', 'Veo 4', 'google', 'Google', {
			price_text: '$0.10–$0.40 per second',
			rates: { per_second_by_resolution: { '720p': 0.1, '4k': 0.4 } }
		});
		expect(listEntry(clip)).toEqual({
			rates: { per_second_by_resolution: { '720p': 0.1, '4k': 0.4 } },
			name: 'Veo 4',
			price_text: '$0.10–$0.40 per second',
			source: 'list'
		});
	});
});

describe('startChips (decision 26)', () => {
	const vertical = row('google/veo-4', 'Veo 4', 'google', 'Google', {
		abilities: ['vertical', 'start_picture'],
		rates: { per_second: 0.4 }
	});
	const sunraClip = row('kling/kling-v4', 'Kling v4', 'kling', 'Kling', {
		abilities: ['start_picture', 'reference_pictures'],
		rates: { per_second: 0.42 }
	});

	it('starts Clips on "Vertical 9:16" only when some row is vertical', () => {
		expect(startChips('video', [sunraClip, vertical])).toEqual(['vertical']);
		// Sunra lists no aspect ratios, so its clips stay visible.
		expect(startChips('video', [sunraClip])).toEqual([]);
		expect(startChips('video', [])).toEqual([]);
	});

	it('starts the checker on "Watches video", whatever the list', () => {
		expect(startChips('reviewer', [])).toEqual(['watches_video']);
		expect(startChips('reviewer', TEXT)).toEqual(['watches_video']);
	});

	it('starts every other slot with no chip on', () => {
		for (const slot of ['image', 'voice', 'planner', 'analyst', 'helper'] as const) {
			expect(startChips(slot, [vertical, ...TEXT])).toEqual([]);
		}
	});
});
