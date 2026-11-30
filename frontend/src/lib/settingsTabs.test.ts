import { describe, expect, it } from 'vitest';
import helpArticles from '../../../backend/app/help_articles.json';
import { settingsTabs, tabForHighlight } from './settingsTabs';
import type { SettingsTab } from './settingsTabs';

// The contract for lib/settingsTabs.ts (the tabs on /settings, held in ?tab=).
//   type SettingsTab = 'money' | 'youtube' | 'api-keys' | 'storage' | 'advanced' | 'app-updates'
//   settingsTabs: { id: SettingsTab; label: string }[]
//     In order, labelled as in the mockups. An unknown ?tab= uses pickTab from videoTabs.ts.
//   tabForHighlight(id: string): SettingsTab
//     The tab that holds an element id (for "Show me" without ?tab=); unknown ids give 'money'.

// The plan's Settings table ("ids kept").
const HIGHLIGHT_TABS: Record<string, SettingsTab> = {
	'setting-monthly-budget': 'money',
	'setting-per-video-cap': 'money',
	'setting-practice-mode': 'money',
	youtube: 'youtube',
	'youtube-connect': 'youtube',
	'api-keys': 'api-keys',
	'setting-retention-days': 'storage',
	'setting-max-storage': 'storage',
	'advanced-settings': 'advanced',
	'media-choices': 'advanced',
	'app-updates': 'app-updates'
};

describe('settingsTabs', () => {
	it('lists the six tabs in order', () => {
		expect(settingsTabs).toEqual([
			{ id: 'money', label: 'Money and practice' },
			{ id: 'youtube', label: 'YouTube' },
			{ id: 'api-keys', label: 'API keys' },
			{ id: 'storage', label: 'Storage' },
			{ id: 'advanced', label: 'AI models' },
			{ id: 'app-updates', label: 'App updates' }
		]);
	});
});

describe('tabForHighlight', () => {
	it.each(Object.entries(HIGHLIGHT_TABS))('puts %s on the %s tab', (id, tab) => {
		expect(tabForHighlight(id)).toBe(tab);
	});

	it('opens the right tab for every Settings "Show me" in the help articles', () => {
		const highlights = (helpArticles as { show_me?: { href: string; highlight: string } }[])
			.filter((article) => article.show_me?.href === '/settings')
			.map((article) => article.show_me!.highlight);
		expect(highlights).toContain('api-keys');
		for (const id of highlights) expect(tabForHighlight(id), id).toBe(HIGHLIGHT_TABS[id]);
	});

	it('falls back to Money and practice for an id it does not know', () => {
		expect(tabForHighlight('no-such-id')).toBe('money');
		expect(tabForHighlight('')).toBe('money');
	});
});
