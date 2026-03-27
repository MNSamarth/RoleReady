import type { TrainingAccentTone } from '../domain/training-presentation';
import type { TrainingSourceKind } from '../domain/training.types';

export interface TrainingPlayerResourceViewModel {
  readonly id: string;
  readonly kind: TrainingSourceKind;
  readonly label: string;
  readonly href: string;
}

export interface TrainingPlayerViewModel {
  readonly id: string;
  readonly title: string;
  readonly description: string;
  readonly badgeLabel: string;
  readonly detailLabel: string;
  readonly progress: number;
  readonly progressLabel: string;
  readonly progressHint: string;
  readonly accent: TrainingAccentTone;
  readonly imageUrl: string;
  readonly imageAlt: string;
  readonly updatedAtLabel: string;
  readonly updatedAt: string;
  readonly resources: readonly TrainingPlayerResourceViewModel[];
}

export interface TrainingPlayerEmptyStateViewModel {
  readonly title: string;
  readonly description: string;
}

export const TRAINING_LIBRARY_EMPTY_STATE: TrainingPlayerEmptyStateViewModel = {
  title: 'No project-backed training flows yet',
  description:
    'Create a project and connect at least one source so the training library can reflect live pipeline progress.',
};

export const TRAINING_RESOURCES_EMPTY_STATE: TrainingPlayerEmptyStateViewModel = {
  title: 'No linked resources yet',
  description:
    'Connected GitHub, Jira, or Confluence links will appear here until dedicated training resource endpoints exist.',
};
