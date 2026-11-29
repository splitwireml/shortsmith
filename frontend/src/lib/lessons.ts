import type { Lesson, Pipeline } from './types';

export function lessonGroups(lessons: Lesson[], pipelines: Pipeline[]) {
	const names = new Map(pipelines.map(({ id, name }) => [id, name]));
	const groups = new Map<number, Lesson[]>();
	for (const lesson of lessons) {
		const group = groups.get(lesson.pipeline_id) ?? [];
		group.push(lesson);
		groups.set(lesson.pipeline_id, group);
	}
	return [...groups].map(([id, lessons]) => ({
		id, name: names.get(id) ?? 'A recipe', lessons, inUse: lessons.filter((lesson) => lesson.active).length
	}));
}
