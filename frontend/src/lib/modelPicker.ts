// The model picker's plain logic (docs/15-model-picker.md, "The picker" and
// Manager decisions 26, 30, 32, 33): filtering a provider's list, maker
// counts, sorting, price wording, and turning a pick or a confirmed price
// into a Settings.model_prices entry. Tested in modelPicker.test.ts.

export type Ability =
	| 'thinks'
	| 'reads_pictures'
	| 'watches_video'
	| 'start_picture'
	| 'reference_pictures'
	| 'vertical';
export type Kind = 'text' | 'image' | 'video' | 'speech'; // GET /api/models kinds
export type ConfirmUnit = 'per_1m_tokens' | 'per_image' | 'per_second' | 'per_minute';
export type Slot = 'video' | 'image' | 'voice' | 'planner' | 'reviewer' | 'analyst' | 'helper';

// The keys of costs.PRICES a saved price may use, plus the two per second.
export interface Rates {
	input_per_1m?: number;
	output_per_1m?: number;
	per_image?: number;
	audio_output_per_1m?: number;
	per_second?: number;
	per_second_by_resolution?: Record<string, number>;
}

// One row of GET /api/models. `rates` null means the price must be confirmed.
export interface ModelRow {
	id: string;
	name: string;
	maker: string;
	maker_name: string;
	created: number | null;
	context: number | null;
	abilities: Ability[];
	price_text: string;
	rates: Rates | null;
	confirm: { unit: ConfirmUnit; suggested: number | null } | null;
	shuts_down: string | null;
	note: string | null;
}

export interface ModelList {
	models: ModelRow[];
	fetched_at: string | null;
	source: 'live' | 'cache' | 'built_in';
	problem: string | null;
}

// One entry of the price store, Settings.model_prices.
export interface ModelPrice {
	rates: Rates;
	name: string;
	price_text: string;
	source: 'list' | 'you';
}

// The catalog kind behind each slot: voices are speech, the wording steps text.
export const SLOT_KINDS: Record<Slot, Kind> = {
	video: 'video',
	image: 'image',
	voice: 'speech',
	planner: 'text',
	reviewer: 'text',
	analyst: 'text',
	helper: 'text'
};

// The unit an exact model id is priced in, per kind (the server's CONFIRM_UNITS).
export const CONFIRM_UNITS: Record<Kind, ConfirmUnit> = {
	text: 'per_1m_tokens',
	image: 'per_image',
	video: 'per_second',
	speech: 'per_minute'
};

export const ABILITY_LABELS: Record<Ability, string> = {
	thinks: 'Thinks',
	reads_pictures: 'Reads pictures',
	watches_video: 'Watches video',
	start_picture: 'Start picture',
	reference_pictures: 'Reference pictures',
	vertical: 'Vertical 9:16'
};

// The "Show only" chips a kind offers; pictures and speech rows carry none.
export const KIND_CHIPS: Record<Kind, Ability[]> = {
	text: ['thinks', 'reads_pictures', 'watches_video'],
	video: ['vertical', 'start_picture', 'reference_pictures'],
	image: [],
	speech: []
};

export function filterRows(
	rows: ModelRow[],
	{ query = '', chips = [], maker = '' }: { query?: string; chips?: Ability[]; maker?: string }
): ModelRow[] {
	const words = query.toLowerCase().split(/\s+/).filter(Boolean);
	return rows.filter((row) => {
		if (maker && row.maker !== maker) return false;
		if (!chips.every((chip) => row.abilities.includes(chip))) return false;
		if (!words.length) return true;
		const fields = [row.id, row.name, row.maker, row.maker_name].map((f) => f.toLowerCase());
		return words.every((word) => fields.some((field) => field.includes(word)));
	});
}

export function makerCounts(rows: ModelRow[]): { maker: string; name: string; count: number }[] {
	const makers = new Map<string, { maker: string; name: string; count: number }>();
	for (const row of rows) {
		// A server that gives no maker (your own server, some ids) leaves ''
		// here; '' already means All makers, so it gets no menu entry of its own.
		if (!row.maker) continue;
		const found = makers.get(row.maker);
		if (found) found.count += 1;
		else makers.set(row.maker, { maker: row.maker, name: row.maker_name, count: 1 });
	}
	const rest = [...makers.values()].sort(
		(a, b) => b.count - a.count || byName(a.name, b.name) || byName(a.maker, b.maker)
	);
	return [{ maker: '', name: 'All makers', count: rows.length }, ...rest];
}

function byName(a: string, b: string): number {
	const [x, y] = [a.toLowerCase(), b.toLowerCase()];
	return x < y ? -1 : x > y ? 1 : 0;
}

function tieBreak(a: ModelRow, b: ModelRow): number {
	return byName(a.name, b.name) || byName(a.id, b.id);
}

// Every figure a row lists, by-resolution ones included.
function figures(rates: Rates): number[] {
	const values: number[] = [];
	for (const [key, value] of Object.entries(rates)) {
		if (key === 'per_second_by_resolution') values.push(...Object.values(value as Record<string, number>));
		else if (typeof value === 'number') values.push(value);
	}
	return values;
}

export function sortRows(rows: ModelRow[], order: 'cheapest' | 'newest' | 'name'): ModelRow[] {
	const sorted = [...rows];
	if (order === 'name') {
		sorted.sort(tieBreak);
	} else if (order === 'newest') {
		sorted.sort((a, b) => (b.created ?? -1) - (a.created ?? -1) || tieBreak(a, b));
	} else {
		// Cheapest first by the highest rate a row lists; rows whose price is
		// still to confirm go last.
		const top = (row: ModelRow) => (row.rates ? Math.max(...figures(row.rates)) : Infinity);
		sorted.sort((a, b) => top(a) - top(b) || tieBreak(a, b));
	}
	return sorted;
}

// $2.00, $0.42, $0.0695: cents, or up to four places for a small price —
// the server's rows._money, so the page and the list read the same.
function money(amount: number): string {
	const text = amount.toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
	const decimals = text.split('.')[1]?.length ?? 0;
	return decimals < 2 ? `$${amount.toFixed(2)}` : `$${text}`;
}

function ratesWords(rates: Rates, kind: Kind): { amount: string; unit: string } {
	if (figures(rates).every((value) => value === 0)) return { amount: 'Free', unit: '' };
	if (rates.per_second !== undefined || rates.per_second_by_resolution !== undefined) {
		const perSecond = [
			...Object.values(rates.per_second_by_resolution ?? {}),
			...(rates.per_second !== undefined ? [rates.per_second] : [])
		];
		// Speech priced a second reads a minute, as a person hears it.
		const shown = kind === 'speech' ? perSecond.map((v) => v * 60) : perSecond;
		const [low, high] = [Math.min(...shown), Math.max(...shown)];
		return {
			amount: low === high ? money(low) : `${money(low)}–${money(high)}`,
			unit: kind === 'speech' ? 'per minute of speech' : 'per second'
		};
	}
	if (rates.per_image !== undefined) return { amount: money(rates.per_image), unit: 'per picture' };
	const parts: { figure: string; label: string }[] = [];
	if (rates.input_per_1m !== undefined) parts.push({ figure: money(rates.input_per_1m), label: 'in' });
	if (rates.output_per_1m !== undefined) parts.push({ figure: money(rates.output_per_1m), label: 'out' });
	if (rates.audio_output_per_1m !== undefined)
		parts.push({ figure: money(rates.audio_output_per_1m), label: 'audio out' });
	return {
		amount: parts.map((p) => p.figure).join(' · '),
		unit: `${parts.map((p) => p.label).join(' · ')}, per 1M tokens`
	};
}

export function priceWords(
	row: { rates: Rates | null; price_text: string },
	kind: Kind,
	provider: string
): { amount: string; unit: string } {
	if (row.rates) return ratesWords(row.rates, kind);
	if (!row.price_text) return { amount: 'Price not listed', unit: '' };
	// A Sunra price with two dollar figures is a range Shortsmith cannot read
	// as one number; the confirm box settles it (decision 33).
	const isRange = provider === 'sunra' && (row.price_text.match(/\$/g) ?? []).length >= 2;
	return { amount: row.price_text, unit: isRange ? "Sunra's range" : '' };
}

// A confirmed price, typed in the confirm's unit, as a price-store entry.
// Its price_text is the confirmed figure in the list's words, so the closed
// row shows the number budgets are planned with (decision 33).
export function confirmEntry(unit: ConfirmUnit, prices: number[], name: string): ModelPrice {
	let rates: Rates;
	let kind: Kind;
	if (unit === 'per_1m_tokens') {
		rates = { input_per_1m: prices[0], output_per_1m: prices[1] };
		kind = 'text';
	} else if (unit === 'per_image') {
		rates = { per_image: prices[0] };
		kind = 'image';
	} else if (unit === 'per_minute') {
		rates = { per_second: prices[0] / 60 }; // speech is stored a second
		kind = 'speech';
	} else {
		rates = { per_second: prices[0] };
		kind = 'video';
	}
	const { amount, unit: unitWords } = ratesWords(rates, kind);
	return {
		rates,
		name,
		price_text: [amount, unitWords].filter(Boolean).join(' '),
		source: 'you'
	};
}

export function listEntry(row: ModelRow): ModelPrice {
	return { rates: row.rates as Rates, name: row.name, price_text: row.price_text, source: 'list' };
}

// The "Show only" chips that start on for a slot. The checker always watches
// video; Clips start on Vertical only when the list has any (decision 26:
// Sunra lists no aspect ratios, so its clips must stay visible).
export function startChips(slot: Slot, rows: ModelRow[]): Ability[] {
	if (slot === 'reviewer') return ['watches_video'];
	if (slot === 'video' && rows.some((row) => row.abilities.includes('vertical')))
		return ['vertical'];
	return [];
}
