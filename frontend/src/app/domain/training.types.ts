import type { ProjectStatus } from './project.types';

export type TrainingSourceKind = 'github' | 'jira' | 'confluence';

export interface TrainingSource {
  readonly kind: TrainingSourceKind;
  readonly label: string;
  readonly url: string;
}

export interface Training {
  readonly id: string;
  readonly title: string;
  readonly description: string | null;
  readonly organizationId: string;
  readonly status: ProjectStatus;
  readonly sources: readonly TrainingSource[];
  readonly createdAt: string;
  readonly updatedAt: string;
}
