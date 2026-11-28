import { describe, expect, it } from 'vitest';
import { VOICE_DEFAULTS, castList, narratedBy, saidLine, withVoiceStyle } from './voiceStyle';
import type { Asset, VideoPlan } from './types';

// Contract: docs/09-who-speaks.md, "Manager decisions" V2-2.

type Scene = NonNullable<VideoPlan['scenes']>[number];

const DEFAULT_VOICE = 'a warm, clear female voice, friendly and calm, at a steady pace';

// Only id, kind, name and voice_prompt matter here; the rest is filler so the type holds.
function asset(overrides: Partial<Asset> = {}): Asset {
	return {
		id: 3,
		created_at: '2026-11-28T09:00:00Z',
		pipeline_id: 1,
		kind: 'character',
		name: 'Mira',
		role: 'curious girl',
		description: '',
		appearance_prompt: 'A girl of about ten in a red raincoat',
		appearance_key: null,
		style_prompt: '',
		style_key: null,
		voice_prompt: '',
		voice_gender: '',
		voice_language: 'en-US',
		voice_id: null,
		voice_sample_key: null,
		active: true,
		...overrides
	};
}

describe('withVoiceStyle', () => {
	it('fills missing or null fields with the server defaults and keeps the rest', () => {
		expect(VOICE_DEFAULTS).toEqual({
			voice_style: 'legacy',
			narrator_name: 'Nova',
			narrator_voice_prompt: DEFAULT_VOICE
		});
		// An app not restarted since V1 answers without the fields at all.
		expect(withVoiceStyle({ name: 'Cats' })).toEqual({ name: 'Cats', ...VOICE_DEFAULTS });
		expect(
			withVoiceStyle({ name: 'Cats', voice_style: null, narrator_name: null, narrator_voice_prompt: null })
		).toEqual({ name: 'Cats', ...VOICE_DEFAULTS });
	});

	it('keeps given values, blank strings included', () => {
		const given = { voice_style: 'characters', narrator_name: '', narrator_voice_prompt: '' } as const;
		expect(withVoiceStyle(given)).toEqual(given);
		const narrator = { voice_style: 'narrator', narrator_name: 'Sage', narrator_voice_prompt: 'a deep voice' } as const;
		expect(withVoiceStyle(narrator)).toEqual(narrator);
	});
});

describe('saidLine', () => {
	it('says who speaks, how, and the words in curly quotes', () => {
		expect(saidLine({ speaker: 'Mira', how: 'warmly', text: 'We found it.' })).toBe(
			'Mira says warmly: “We found it.”'
		);
	});

	it('leaves out a blank how', () => {
		const expected = 'Arun says: “Let’s go.”';
		expect(saidLine({ speaker: 'Arun', how: '', text: 'Let’s go.' })).toBe(expected);
		expect(saidLine({ speaker: 'Arun', text: 'Let’s go.' })).toBe(expected);
		// The backend strips `how` before deciding (clip_audio.said_line).
		expect(saidLine({ speaker: 'Arun', how: '  ', text: 'Let’s go.' })).toBe(expected);
	});
});

describe('castList', () => {
	const plan: VideoPlan = {
		voice_style: 'characters',
		cast: [
			{ name: 'Professor Paws', voice: 'a slow, deep, kindly voice', look: 'a grey cat in round glasses', asset_id: null },
			{ name: 'Mira', voice: 'the planner’s guess', look: 'a girl in red', asset_id: 3 },
			{ name: 'Bo', voice: 'a gruff voice', look: 'a tall man', asset_id: 4 },
			{ name: 'Old library', voice: 'a creaky voice', look: 'dusty shelves', asset_id: 5 },
			{ name: 'Gone', voice: 'a thin voice', look: 'a ghost', asset_id: 99 }
		]
	};

	it('marks your characters, prefers their voice words, and keeps plan order', () => {
		const assets = [
			asset({ id: 3, name: 'Mira', voice_prompt: 'a bright, quick girl’s voice' }),
			asset({ id: 4, name: 'Bo', voice_prompt: '   ' }),
			asset({ id: 5, kind: 'environment', name: 'Old library', voice_prompt: 'an echoing hall' })
		];
		expect(castList(plan, assets)).toEqual([
			// Invented: cast voice and look.
			{ name: 'Professor Paws', voice: 'a slow, deep, kindly voice', look: 'a grey cat in round glasses', yours: false },
			// Yours with voice words: those win; the picture shows the look.
			{ name: 'Mira', voice: 'a bright, quick girl’s voice', look: '', yours: true },
			// Yours with blank voice words: the cast voice, as the clip is told (M5).
			{ name: 'Bo', voice: 'a gruff voice', look: '', yours: true },
			// A setting is not a character, and an unknown id is nobody's.
			{ name: 'Old library', voice: 'a creaky voice', look: 'dusty shelves', yours: false },
			{ name: 'Gone', voice: 'a thin voice', look: 'a ghost', yours: false }
		]);
	});

	it('is empty for a plan without a cast and fills missing words with blanks', () => {
		expect(castList({ scenes: [] }, [asset()])).toEqual([]);
		expect(castList({ cast: [{ name: 'Bo' }] }, [])).toEqual([
			{ name: 'Bo', voice: '', look: '', yours: false }
		]);
	});
});

describe('narratedBy', () => {
	const mira = asset({ id: 3, name: 'Mira' });
	const narratorPlan: VideoPlan = {
		voice_style: 'narrator',
		narrator: { name: 'Nova', voice: DEFAULT_VOICE }
	};
	const narrated: Scene = { narration: 'Cats sleep sixteen hours a day.', speaker_id: null };

	it('names the character who speaks, as today, whoever makes the voices', () => {
		const spoken: Scene = { narration: 'Hello there.', speaker_id: 3 };
		expect(narratedBy(spoken, {}, [mira], false)).toBe('Mira');
		expect(narratedBy(spoken, narratorPlan, [mira], true)).toBe('Mira');
	});

	it('names the plan’s narrator only while voices come from Google', () => {
		expect(narratedBy(narrated, narratorPlan, [mira], true)).toBe('Nova');
		// Otherwise the Settings narrator voice speaks: no label rather than a wrong one.
		expect(narratedBy(narrated, narratorPlan, [mira], false)).toBe('');
	});

	it('is blank for a legacy plan or a scene with no narration', () => {
		expect(narratedBy(narrated, { voice_style: 'legacy' }, [mira], true)).toBe('');
		expect(narratedBy(narrated, {}, [mira], true)).toBe('');
		expect(narratedBy({ narration: '', speaker_id: null }, narratorPlan, [mira], true)).toBe('');
	});
});
