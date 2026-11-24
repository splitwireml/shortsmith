import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';
import { fetchEstimate } from './estimate';

// No network: the estimate only builds a query string for the server.
vi.mock('./api', () => ({ api: { get: vi.fn() } }));
const get = vi.mocked(api.get);

// Every query param of the one call made, as a plain object.
function sentQuery(): Record<string, string> {
	expect(get).toHaveBeenCalledTimes(1);
	const url = new URL(String(get.mock.calls[0][0]), 'http://localhost');
	expect(url.pathname).toBe('/costs/estimate');
	return Object.fromEntries(url.searchParams);
}

beforeEach(() => {
	get.mockReset();
	get.mockResolvedValue({ per_video_usd: 1.25, per_month_usd: 18.75 });
});

describe('fetchEstimate', () => {
	// Clip length values differ from the server defaults (15 and 10) so a
	// forgotten param cannot pass by luck.
	it('sends the clip length and keyframes=true alongside the pace and size', async () => {
		await expect(
			fetchEstimate({
				target_seconds: 60,
				every_days: 2,
				videos_per_run: 1,
				video_resolution: '720p',
				clip_seconds: 8,
				clip_buffer_pct: 20,
				keyframes: true
			})
		).resolves.toEqual({
			per_video_usd: 1.25,
			per_month_usd: 18.75
		});
		expect(sentQuery()).toEqual({
			seconds: '60',
			every_days: '2',
			videos_per_run: '1',
			resolution: '720p',
			clip_seconds: '8',
			clip_buffer_pct: '20',
			keyframes: 'true'
		});
	});

	it('says keyframes=false out loud when the switch is off', async () => {
		await fetchEstimate({
			target_seconds: 45,
			every_days: 7,
			videos_per_run: 3,
			video_resolution: '1080p',
			clip_seconds: 12,
			clip_buffer_pct: 0,
			keyframes: false
		});
		expect(sentQuery()).toEqual({
			seconds: '45',
			every_days: '7',
			videos_per_run: '3',
			resolution: '1080p',
			clip_seconds: '12',
			clip_buffer_pct: '0',
			keyframes: 'false'
		});
	});
});
