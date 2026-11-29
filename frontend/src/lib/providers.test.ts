import { describe, expect, it } from 'vitest';
import {
	PROVIDER_LABELS,
	agentProviderChoices,
	charactersAllowed,
	providerChoices,
	serverSetsEffort,
	switchAgentProvider,
	switchProvider
} from './providers';

// Contract: docs/08-providers.md, docs/14, docs/15.

describe('providerChoices', () => {
	it('offers Google, OpenRouter, Sunra, OpenAI and Your own server for pictures and voice', () => {
		expect(providerChoices('image')).toEqual([
			'google',
			'openrouter',
			'sunra',
			'openai',
			'openai_compatible'
		]);
		expect(providerChoices('voice')).toEqual([
			'google',
			'openrouter',
			'sunra',
			'openai',
			'openai_compatible'
		]);
	});

	it('offers no OpenAI or Your own server for clips', () => {
		expect(providerChoices('video')).toEqual(['google', 'openrouter', 'sunra']);
	});

	it('uses distinct labels for OpenAI and Your own server', () => {
		expect(PROVIDER_LABELS.openai).toBe('OpenAI');
		expect(PROVIDER_LABELS.openai_compatible).toBe('Your own server');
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
		['image', 'openai_compatible', { image_provider: 'openai_compatible', image_model: '' }],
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
		],
		[
			'voice',
			'openai_compatible',
			{ voice_provider: 'openai_compatible', voice_model: '', narrator_voice: 'alloy' }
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
		['image_provider', 'openai_compatible'],
		['voice_provider', 'openrouter'],
		['voice_provider', 'sunra'],
		['voice_provider', 'openai'],
		['voice_provider', 'openai_compatible']
	] as const)('blocks characters when %s is %s', (field, provider) => {
		expect(charactersAllowed({ ...allGoogle, [field]: provider })).toBe(false);
	});
});

describe('wording steps on all five providers (docs/15)', () => {
	it('offers all five for planner, analyst and helper, and only Google and OpenRouter for reviewer', () => {
		for (const role of ['planner', 'analyst', 'helper'] as const) {
			expect(agentProviderChoices(role)).toEqual([
				'google',
				'openrouter',
				'sunra',
				'openai',
				'openai_compatible'
			]);
		}
		expect(agentProviderChoices('reviewer')).toEqual(['google', 'openrouter']);
	});

	// Only that role's two fields, so a switch never touches another wording step or a media kind.
	it.each([
		['planner', 'google', { planner_provider: 'google', planner_model: 'gemini-4-hydrogen' }],
		[
			'planner',
			'openrouter',
			{ planner_provider: 'openrouter', planner_model: 'google/gemini-4-hydrogen' }
		],
		['planner', 'sunra', { planner_provider: 'sunra', planner_model: 'google/gemini-4-argon' }],
		['planner', 'openai', { planner_provider: 'openai', planner_model: 'gpt-6.2-sol' }],
		[
			'planner',
			'openai_compatible',
			{ planner_provider: 'openai_compatible', planner_model: '' }
		],
		['reviewer', 'google', { reviewer_provider: 'google', reviewer_model: 'gemini-4-argon' }],
		[
			'reviewer',
			'openrouter',
			{ reviewer_provider: 'openrouter', reviewer_model: 'google/gemini-4-argon' }
		],
		['analyst', 'google', { analyst_provider: 'google', analyst_model: 'gemini-4-hydrogen' }],
		[
			'analyst',
			'openrouter',
			{ analyst_provider: 'openrouter', analyst_model: 'google/gemini-4-hydrogen' }
		],
		['helper', 'google', { helper_provider: 'google', helper_model: 'gemini-4-hydrogen' }],
		[
			'helper',
			'openrouter',
			{ helper_provider: 'openrouter', helper_model: 'google/gemini-4-hydrogen' }
		]
	] as const)('%s on %s fills only its own provider and default model', (role, provider, expected) => {
		expect(switchAgentProvider(role, provider)).toEqual(expected);
	});

	it('leaves the effort to the server on Sunra and your own server only', () => {
		expect(['google', 'openrouter', 'sunra', 'openai', 'openai_compatible', undefined]
			.filter(serverSetsEffort)).toEqual(['sunra', 'openai_compatible']);
	});
});
