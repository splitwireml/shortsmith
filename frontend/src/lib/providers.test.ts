import { describe, expect, it } from 'vitest';
import { charactersAllowed, providerChoices, switchProvider } from './providers';

// Contract: docs/08-providers.md, "Manager decisions > P2".

describe('providerChoices', () => {
	it('offers Google first, then OpenRouter, Sunra and OpenAI for pictures and voice', () => {
		expect(providerChoices('image')).toEqual(['google', 'openrouter', 'sunra', 'openai']);
		expect(providerChoices('voice')).toEqual(['google', 'openrouter', 'sunra', 'openai']);
	});

	it('offers no OpenAI for clips, since OpenAI makes no videos', () => {
		expect(providerChoices('video')).toEqual(['google', 'openrouter', 'sunra']);
	});
});

describe('switchProvider', () => {
	// Exactly the fields to assign to the form: nothing from another kind may be overwritten.
	it.each([
		['video', 'google', { video_provider: 'google', video_model: 'gemini-omni-1.2-flash' }],
		[
			'video',
			'openrouter',
			{ video_provider: 'openrouter', video_model: 'google/gemini-omni-1.2-flash' }
		],
		['video', 'sunra', { video_provider: 'sunra', video_model: 'google/gemini-omni-1.2-flash' }],
		['image', 'google', { image_provider: 'google', image_model: 'gemini-nano-banana-2.1' }],
		[
			'image',
			'openrouter',
			{ image_provider: 'openrouter', image_model: 'google/gemini-nano-banana-2.1' }
		],
		['image', 'sunra', { image_provider: 'sunra', image_model: 'google/gemini-nano-banana-2.1' }],
		['image', 'openai', { image_provider: 'openai', image_model: 'gpt-image-2.6-sunburst' }],
		[
			'voice',
			'google',
			{ voice_provider: 'google', voice_model: 'gemini-3.8-flash-tts', narrator_voice: 'Kore' }
		],
		[
			'voice',
			'openrouter',
			{
				voice_provider: 'openrouter',
				voice_model: 'google/gemini-3.8-flash-tts',
				narrator_voice: 'Kore'
			}
		],
		[
			'voice',
			'sunra',
			{
				voice_provider: 'sunra',
				voice_model: 'google/gemini-3.8-flash-tts',
				narrator_voice: 'Kore'
			}
		],
		[
			'voice',
			'openai',
			{ voice_provider: 'openai', voice_model: 'gpt-4o-mini-tts', narrator_voice: 'alloy' }
		]
	] as const)('%s from %s fills the provider default', (kind, provider, expected) => {
		expect(switchProvider(kind, provider)).toEqual(expected);
	});
});

describe('charactersAllowed', () => {
	const allGoogle = { video_provider: 'google', image_provider: 'google', voice_provider: 'google' };

	it('allows characters when clips, pictures and voices all come from Google', () => {
		expect(charactersAllowed(allGoogle)).toBe(true);
	});

	it.each([
		['video_provider', 'openrouter'],
		['video_provider', 'sunra'],
		['image_provider', 'openrouter'],
		['image_provider', 'sunra'],
		['image_provider', 'openai'],
		['voice_provider', 'openrouter'],
		['voice_provider', 'sunra'],
		['voice_provider', 'openai']
	] as const)('blocks characters when %s is %s', (field, provider) => {
		expect(charactersAllowed({ ...allGoogle, [field]: provider })).toBe(false);
	});
});
