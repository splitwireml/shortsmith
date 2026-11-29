// Who makes the clips, pictures and voices and runs the wording steps, and the
// model each one starts with (docs/08, docs/14, docs/15). Plain data so the rules
// can be tested.

import type { Settings } from './types';

export type MediaKind = 'video' | 'image' | 'voice';
export type Provider = 'google' | 'openrouter' | 'sunra' | 'openai' | 'openai_compatible';

export const PROVIDER_LABELS: Record<Provider, string> = {
	google: 'Google',
	openrouter: 'OpenRouter',
	sunra: 'Sunra',
	openai: 'OpenAI',
	openai_compatible: 'Your own server'
};

// The starting model for each kind and provider, in the order offered.
// The server refuses a model it has no price for, so these match its list;
// your own server's models are yours to name. OpenAI and your own server make
// no videos.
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
		openai: 'gpt-image-2.6-sunburst',
		openai_compatible: ''
	},
	voice: {
		google: 'gemini-3.8-flash-tts',
		openrouter: 'google/gemini-3.8-flash-tts',
		sunra: 'google/gemini-3.8-flash-tts',
		openai: 'gpt-4o-mini-tts',
		openai_compatible: ''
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
	// OpenAI and your own server take OpenAI's voice names; the others Gemini's.
	const narrator_voice =
		provider === 'openai' || provider === 'openai_compatible' ? 'alloy' : 'Kore';
	return { voice_provider: provider, voice_model: model, narrator_voice };
}

// The four wording steps run on any provider (docs/15), except that only
// Google and OpenRouter models can watch the video the reviewer checks.
export type AgentRole = 'planner' | 'reviewer' | 'analyst' | 'helper';

// Each step's starting model on Google; OpenRouter names it with the maker in front.
const AGENT_MODELS: Record<AgentRole, string> = {
	planner: 'gemini-4-hydrogen',
	reviewer: 'gemini-4-argon',
	analyst: 'gemini-4-hydrogen',
	helper: 'gemini-4-hydrogen'
};

export function agentProviderChoices(role: AgentRole): Provider[] {
	return role === 'reviewer'
		? ['google', 'openrouter']
		: ['google', 'openrouter', 'sunra', 'openai', 'openai_compatible'];
}

// Only this step's two fields, so a switch never touches another step or a media kind.
export function switchAgentProvider(role: AgentRole, provider: Provider): Partial<Settings> {
	const google = AGENT_MODELS[role];
	const model: Record<Provider, string> = {
		google,
		openrouter: `google/${google}`,
		sunra: 'google/gemini-4-argon', // the Gemini text model Sunra's list is known to have
		openai: 'gpt-6.2-sol',
		openai_compatible: ''
	};
	const fields: Partial<Settings> = {};
	fields[`${role}_provider`] = provider;
	fields[`${role}_model`] = model[provider];
	return fields;
}

// Sunra and your own server get no effort setting, since a server may reject
// it, so their effort is the server's own (the backend's run_agent agrees).
export function serverSetsEffort(provider: string | undefined): boolean {
	return provider === 'sunra' || provider === 'openai_compatible';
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
