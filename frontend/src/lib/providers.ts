// Who may make the clips, pictures and voices and run the wording steps
// (docs/08, docs/14, docs/15). The model itself comes from the picker
// (lib/modelPicker.ts); there are no default-model tables here any more.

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

// OpenAI and your own server make no videos.
export function providerChoices(kind: MediaKind): Provider[] {
	return kind === 'video'
		? ['google', 'openrouter', 'sunra']
		: ['google', 'openrouter', 'sunra', 'openai', 'openai_compatible'];
}

// The four wording steps run on any provider (docs/15), except that only
// Google and OpenRouter models can watch the video the reviewer checks.
export type AgentRole = 'planner' | 'reviewer' | 'analyst' | 'helper';

export function agentProviderChoices(role: AgentRole): Provider[] {
	return role === 'reviewer'
		? ['google', 'openrouter']
		: ['google', 'openrouter', 'sunra', 'openai', 'openai_compatible'];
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
