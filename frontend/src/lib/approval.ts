import type { Video } from './types';

export function approveLabel(video: Video, practiceNow: boolean): string {
	if (video.practice) return 'Approve practice video';
	return practiceNow ? 'Approve (nothing uploaded)' : 'Approve and publish';
}

export function approvalExplanation(video: Video, practiceNow: boolean): string {
	if (video.practice) {
		return 'Approving finishes this practice run and nothing is uploaded to YouTube. Reject throws it away.';
	}
	return practiceNow
		? 'Practice mode is on: approving finishes this practice run and nothing is uploaded to YouTube. Reject throws it away.'
		: 'Approve publishes this video. Reject throws it away.';
}

export function approvedMessage(video: Video, practiceNow: boolean): string {
	return video.practice || practiceNow
		? 'Approved. This will finish without uploading to YouTube.'
		: 'Approved. It will be published in a moment.';
}
