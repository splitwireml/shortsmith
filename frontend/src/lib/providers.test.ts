import { describe, expect, it } from 'vitest';
import {
	PROVIDER_LABELS,
	agentProviderChoices,
	charactersAllowed,
	providerChoices,
	serverSetsEffort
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

	it('leaves the effort to the server on Sunra and your own server only', () => {
		expect(['google', 'openrouter', 'sunra', 'openai', 'openai_compatible', undefined]
			.filter(serverSetsEffort)).toEqual(['sunra', 'openai_compatible']);
	});
});
