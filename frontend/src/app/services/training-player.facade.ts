import { computed, inject, Injectable } from '@angular/core';
import type { ProjectStatus } from '../domain/project.types';
import {
  formatConnectedSourceLabel,
  getTrainingCoverAsset,
  trainingStatusToAccent,
  trainingStatusToLabel,
  trainingStatusToProgress,
} from '../domain/training-presentation';
import type { Training } from '../domain/training.types';
import type {
  TrainingPlayerViewModel,
} from '../video-player/video-player.models';
import { TrainingCollectionFacade } from './training-collection.facade';

@Injectable({ providedIn: 'root' })
export class TrainingPlayerFacade {
  private readonly trainingCollection = inject(TrainingCollectionFacade);

  readonly isLoading = this.trainingCollection.isLoading;
  readonly errorMessage = this.trainingCollection.errorMessage;
  readonly trainingLibrary = computed(() =>
    [...this.trainingCollection.trainings()]
      .sort(compareTrainingsForLibrary)
      .map(toTrainingPlayerViewModel),
  );
}

function toTrainingPlayerViewModel(training: Training): TrainingPlayerViewModel {
  const cover = getTrainingCoverAsset(training.id);
  const progress = trainingStatusToProgress(training.status);

  // TODO(api): Replace this project-backed training player view with real training modules,
  // lesson ordering, signed media URLs, and completion checkpoints once backend endpoints exist.
  return {
    id: training.id,
    title: training.title,
    description: training.description?.trim() || 'No project description provided yet.',
    badgeLabel: trainingStatusToLabel(training.status),
    detailLabel: formatConnectedSourceLabel(training.sources.length),
    progress,
    progressLabel: `${progress}% pipeline progress`,
    progressHint: trainingStatusToHint(training.status),
    accent: trainingStatusToAccent(training.status),
    imageUrl: cover.url,
    imageAlt: `${training.title} cover image placeholder: ${cover.alt}`,
    updatedAtLabel: formatUpdatedAtLabel(training.updatedAt),
    updatedAt: training.updatedAt,
    resources: training.sources.map((source) => ({
      id: `${training.id}-${source.kind}`,
      kind: source.kind,
      label: source.label,
      href: source.url,
    })),
  };
}

function compareTrainingsForLibrary(left: Training, right: Training): number {
  const priorityDelta = trainingStatusPriority(left.status) - trainingStatusPriority(right.status);
  if (priorityDelta !== 0) {
    return priorityDelta;
  }
  return Date.parse(right.updatedAt) - Date.parse(left.updatedAt);
}

function trainingStatusPriority(status: ProjectStatus): number {
  switch (status) {
    case 'completed':
      return 0;
    case 'generating_assets':
      return 1;
    case 'ingestion_completed':
      return 2;
    case 'ingesting':
      return 3;
    case 'created':
      return 4;
    case 'failed':
      return 5;
  }
}

function trainingStatusToHint(status: ProjectStatus): string {
  switch (status) {
    case 'completed':
      return 'Generated assets are available for review on the linked project.';
    case 'generating_assets':
      return 'Asset generation is running. Final media playback is not wired yet.';
    case 'ingestion_completed':
      return 'Sources are ready. The next backend step is asset generation.';
    case 'ingesting':
      return 'Source ingestion is still running for this project.';
    case 'created':
      return 'Connect at least one source to start producing training materials.';
    case 'failed':
      return 'This pipeline needs attention before learners can review generated content.';
  }
}

function formatUpdatedAtLabel(value: string): string {
  const timestamp = Date.parse(value);
  if (Number.isNaN(timestamp)) {
    return 'Updated recently';
  }

  return `Updated ${new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(timestamp)}`;
}
