// Who makes the clips, pictures and voices, and the model each one starts
// with (docs/08-providers.md). Plain data so the rules can be tested.

import type { Settings } from './types';

export type MediaKind = 'video' | 'image' | 'voice';
export type Provider = 'google' | 'openrouter' | 'sunra' | 'openai';

export const PROVIDER_LABELS: Record<Provider, string> = {
	google: 'Google',
	openrouter: 'OpenRouter',
	sunra: 'Sunra',
	openai: 'OpenAI or compatible'
};

// The starting model for each kind and provider, in the order offered.
// The server refuses a model it has no price for, so these match its list.
// OpenAI makes no videos.
const MODELS: Record<MediaKind, Partial<Record<Provider, string>>> = {
	video: {
		google: 'gemini-omni-1.2-flash',
		openrouter: 'google/gemini-omni-1.2-flash',
		sunra: 'google/gemini-omni-1.2-flash'
	},
	image: {
		google: 'gemini-nano-banana-2.1',
		openrouter: 'google/gemini-nano-banana-2.1',
		sunra: 'google/gemini-nano-banana-2.1',
		openai: 'gpt-image-2.6-sunburst'
	},
	voice: {
		google: 'gemini-3.8-flash-tts',
		openrouter: 'google/gemini-3.8-flash-tts',
		sunra: 'google/gemini-3.8-flash-tts',
		openai: 'gpt-4o-mini-tts'
	}
};

export function providerChoices(kind: MediaKind): Provider[] {
	return Object.keys(MODELS[kind]) as Provider[];
}

// Only this kind's fields, so a switch never touches another kind's choice.
export function switchProvider(kind: MediaKind, provider: Provider): Partial<Settings> {
	const model = MODELS[kind][provider] ?? '';
	if (kind === 'video') return { video_provider: provider, video_model: model };
	if (kind === 'image') return { image_provider: provider, image_model: model };
	// OpenAI has its own preset voices; the others speak with Gemini's.
	const narrator_voice = provider === 'openai' ? 'alloy' : 'Kore';
	return { voice_provider: provider, voice_model: model, narrator_voice };
}

// The four wording steps run on Google or OpenRouter (docs/14-agents-on-openrouter.md).
export type AgentRole = 'planner' | 'reviewer' | 'analyst' | 'helper';
export type AgentProvider = 'google' | 'openrouter';

// Each step's starting model on Google; OpenRouter names it with the maker in front.
const AGENT_MODELS: Record<AgentRole, string> = {
	planner: 'gemini-4-hydrogen',
	reviewer: 'gemini-4-argon',
	analyst: 'gemini-4-hydrogen',
	helper: 'gemini-4-hydrogen'
};

export function agentProviderChoices(): AgentProvider[] {
	return ['google', 'openrouter'];
}

// Only this step's two fields, so a switch never touches another step or a media kind.
export function switchAgentProvider(role: AgentRole, provider: AgentProvider): Partial<Settings> {
	const model = AGENT_MODELS[role];
	const fields: Partial<Settings> = {};
	fields[`${role}_provider`] = provider;
	fields[`${role}_model`] = provider === 'openrouter' ? `google/${model}` : model;
	return fields;
}

// Mirrors the server's assets.characters_allowed. An app not restarted
// since the update answers without these fields; Google is their default.
export function charactersAllowed(
	settings: Pick<Settings, 'video_provider' | 'image_provider' | 'voice_provider'>
): boolean {
	return [settings.video_provider, settings.image_provider, settings.voice_provider].every(
		(provider) => (provider ?? 'google') === 'google'
	);
}
