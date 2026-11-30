// Shapes that come back from the server. The backend table classes
// are the source of truth; these mirror them for the browser.

import type { ModelPrice, Rates, Slot } from './modelPicker';

export type ApprovalMode = 'manual' | 'auto';
export type Visibility = 'private' | 'unlisted' | 'public';
export type VideoStatus =
	| 'queued'
	| 'generating'
	| 'reviewing'
	| 'awaiting_approval'
	| 'approved'
	| 'publishing'
	| 'published'
	| 'rejected'
	| 'failed'
	| 'archived';

export interface PipelineInput {
	name: string;
	niche: string;
	objective: string;
	audience: string;
	region_notes: string;
	genre: string;
	art_style: string;
	target_seconds: number;
	every_days: number;
	videos_per_run: number;
	approval_mode: ApprovalMode;
	auto_approve_score: number;
	visibility: Visibility;
	extra_notes: string;
	video_resolution: VideoResolution;
	clip_seconds: number;
	clip_buffer_pct: number;
	keyframes: boolean;
	voice_style: VoiceStyle;
	narrator_name: string;
	narrator_voice_prompt: string;
	match_look: boolean;
	look_setting_words: string;
	look_cast_words: string;
	look_setting_key: string | null;
	look_cast_key: string | null;
}

// Who speaks in a recipe's videos; "legacy" is how videos spoke before.
export type VoiceStyle = 'legacy' | 'narrator' | 'characters';

export type VideoResolution = '360p' | '720p' | '1080p' | '4k';

export interface Pipeline extends PipelineInput {
	id: number;
	created_at: string;
	active: boolean;
	last_run_at: string | null;
	// Only the one-recipe answer carries these; lists leave it out.
	assets?: Asset[];
}

export type AssetKind = 'character' | 'environment';

export interface Asset {
	id: number;
	created_at: string;
	pipeline_id: number;
	kind: AssetKind;
	name: string;
	role: string;
	description: string;
	appearance_prompt: string;
	appearance_key: string | null;
	style_prompt: string;
	style_key: string | null;
	voice_prompt: string;
	voice_gender: string;
	voice_language: string;
	voice_id: string | null;
	voice_sample_key: string | null;
	active: boolean;
}

export interface AssetInput {
	kind: AssetKind;
	name: string;
	role: string;
	description: string;
	appearance_prompt: string;
	style_prompt: string;
	voice_prompt: string;
	voice_gender: string;
	voice_language: string;
	active: boolean;
}

export interface Settings {
	id: number | null;
	created_at: string;
	monthly_budget_usd: number;
	per_video_cap_usd: number;
	retention_days: number;
	max_storage_gb: number;
	practice_mode: boolean;
	onboarding_done: boolean;
	auto_update: boolean;
	planner_model: string;
	planner_effort: string;
	reviewer_model: string;
	reviewer_effort: string;
	analyst_model: string;
	analyst_effort: string;
	helper_model: string;
	helper_effort: string;
	video_model: string;
	image_model: string;
	voice_model: string;
	// Who makes clips, pictures and voices (lib/providers.ts); the three
	// models above are that provider's names.
	video_provider: string;
	image_provider: string;
	voice_provider: string;
	// The preset voice that speaks narration while voices are not Google's.
	narrator_voice: string;
	// Where each wording step runs (lib/providers.ts); its model above is
	// that provider's name.
	planner_provider: string;
	reviewer_provider: string;
	analyst_provider: string;
	helper_provider: string;
	// The price store (docs/15): a price for every model picked from a list.
	model_prices: Record<string, ModelPrice>;
	// Read-only, for the closed picker rows: each slot's friendly name and
	// price (backend api/settings.py, decision 29).
	chosen: Record<Slot, { name: string; price_text: string; rates: Rates | null }>;
}

export interface UpdateInfo {
	can_update: boolean | null;
	version: string | null;
	version_date: string | null;
	behind: number;
	changes: string[];
	problem: string | null;
	checked_at: string | null;
	started_at: string;
}

export interface SystemCheck {
	name: string;
	ok: boolean;
	message: string;
}

export interface KeyStatus {
	gemini: boolean;
	openrouter: boolean;
	sunra: boolean;
	openai: boolean;
	openai_compatible: boolean;
	openai_compatible_base_url: string;
}

export interface StatusResponse {
	checks: SystemCheck[];
	onboarding_done: boolean;
	practice_mode: boolean;
}

export interface VideoPlan {
	title?: string;
	hook?: string;
	description?: string;
	tags?: string[];
	style_bible?: string;
	thumbnail_prompt?: string;
	scenes?: {
		prompt?: string;
		seconds?: number;
		narration?: string;
		asset_ids?: number[];
		speaker_id?: number | null;
		lines?: SpokenLine[];
	}[];
	cast?: CastMember[];
	// Copied from the recipe when the video was planned; missing = legacy.
	voice_style?: VoiceStyle;
	narrator?: { name?: string; voice?: string };
}

export interface CastMember {
	name?: string;
	voice?: string;
	look?: string;
	asset_id?: number | null;
}

export interface SpokenLine {
	speaker?: string;
	how?: string;
	text?: string;
}

export interface VideoReview {
	score?: number;
	summary?: string;
	bad_clips?: { index?: number; problem?: string; better_prompt?: string }[];
}

export interface Video {
	id: number;
	created_at: string;
	pipeline_id: number;
	status: VideoStatus;
	is_test: boolean;
	practice: boolean;
	title: string;
	plan: VideoPlan | null;
	review: VideoReview | null;
	review_rounds: number;
	error: string | null;
	failed_status: VideoStatus | null;
	youtube_id: string | null;
	published_at: string | null;
	rating: number;
	media_deleted_at: string | null;
}

export interface Clip {
	id: number;
	created_at: string;
	video_id: number;
	index: number;
	prompt: string;
	seconds: number;
	storage_key: string | null;
	// The clip file actually on disk, or null before it is made. Differs from
	// storage_key for a clip flagged for a remake, whose earlier file remains.
	file: string | null;
	// The start and end picture files on disk, or null before they are made.
	// A scene that carries on from the last one shares its end picture here.
	start_frame: string | null;
	end_frame: string | null;
}

export interface CostEvent {
	id: number;
	created_at: string;
	pipeline_id: number | null;
	video_id: number | null;
	stage: string;
	model: string;
	input_tokens: number;
	output_tokens: number;
	units: number;
	unit_kind: string;
	cost_usd: number;
	reason: string;
}

export interface Snapshot {
	id: number;
	created_at: string;
	video_id: number;
	checkpoint_hours: number;
	views: number;
	likes: number;
	comments: number;
	avg_view_seconds: number | null;
	avg_view_percent: number | null;
	shares: number | null;
	subscribers_gained: number | null;
}

export interface VideoDetail extends Video {
	clips: Clip[];
	cost_events: CostEvent[];
	snapshots: Snapshot[];
}

export interface CostsSummary {
	total_usd: number;
	by_stage: Record<string, number>;
	by_pipeline: { pipeline_id: number | null; name: string | null; usd: number }[];
	by_day: { day: string; usd: number }[];
	by_video: { video_id: number; title: string | null; usd: number }[];
	cost_per_view: number | null;
	month: { spent_usd: number; budget_usd: number; projected_usd: number };
}

export interface Lesson {
	id: number;
	created_at: string;
	pipeline_id: number;
	video_id: number | null;
	text: string;
	source: 'analytics' | 'you' | string;
	active: boolean;
}

export interface InsightVideo {
	id: number;
	title: string;
	published_at: string | null;
	views: number;
	likes: number;
	comments: number;
	avg_view_percent: number | null;
	cost_usd: number;
	pipeline_id?: number;
	shares?: number | null;
	subscribers_gained?: number | null;
	snapshots?: Pick<Snapshot, 'checkpoint_hours' | 'views' | 'avg_view_percent'>[];
}

export interface InsightsResponse {
	lessons: Lesson[];
	videos: InsightVideo[];
}

export interface YoutubeStatus {
	connected: boolean;
	channel_title: string | null;
	needs_reconnect: boolean;
	can_connect: boolean;
}
