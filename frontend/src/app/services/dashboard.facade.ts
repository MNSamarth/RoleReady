import { computed, inject, Injectable } from '@angular/core';
import type { Training } from '../domain/training.types';
import {
  formatConnectedSourceLabel,
  formatSourceCountLabel,
  getTrainingCoverAsset,
  trainingStatusToAccent,
  trainingStatusToLabel,
  trainingStatusToProgress,
} from '../domain/training-presentation';
import {
  type DashboardSummaryCardViewModel,
  type TrainingCardViewModel,
} from '../dashboard/dashboard.models';
import { TrainingCollectionFacade } from './training-collection.facade';

@Injectable({ providedIn: 'root' })
export class DashboardFacade {
  private readonly trainingCollection = inject(TrainingCollectionFacade);

  readonly trainings = this.trainingCollection.trainings;
  readonly isLoading = this.trainingCollection.isLoading;
  readonly errorMessage = this.trainingCollection.errorMessage;

  readonly managerSummaryCards = computed(() => buildManagerSummaryCards(this.trainings()));
  readonly managerTrainings = computed(() => this.trainings().map(toTrainingCardViewModel));
  readonly internInProgressTrainings = computed(() =>
    this.trainings()
      .filter((training) => training.status !== 'completed')
      .map(toTrainingCardViewModel),
  );
  readonly internCompletedTrainings = computed(() =>
    this.trainings()
      .filter((training) => training.status === 'completed')
      .map(toTrainingCardViewModel),
  );
  readonly overallProgress = computed(() => {
    const trainings = this.trainings();
    if (trainings.length === 0) return 0;

    const totalProgress = trainings.reduce(
      (sum, training) => sum + trainingStatusToProgress(training.status),
      0,
    );
    return Math.round(totalProgress / trainings.length);
  });
}

function buildManagerSummaryCards(
  trainings: readonly Training[],
): readonly DashboardSummaryCardViewModel[] {
  const total = trainings.length;
  const completed = trainings.filter((training) => training.status === 'completed').length;
  const inFlight = trainings.filter(
    (training) =>
      training.status === 'ingesting' ||
      training.status === 'ingestion_completed' ||
      training.status === 'generating_assets',
  ).length;
  const needsAttention = trainings.filter(
    (training) => training.status === 'created' || training.status === 'failed',
  ).length;

  return [
    {
      id: 'completed',
      eyebrow: 'Pipeline Summary',
      title: 'Completed',
      description:
        total === 0
          ? 'No projects have completed the training pipeline yet.'
          : `${completed} of ${total} projects have generated reviewable assets.`,
      metric: String(completed),
      metricLabel: 'Ready',
      progress: ratioToPercent(completed, total),
      accent: 'ocean',
    },
    {
      id: 'in-flight',
      eyebrow: 'Pipeline Summary',
      title: 'In Flight',
      description:
        total === 0
          ? 'Projects in ingestion or generation will surface here.'
          : `${inFlight} projects are actively ingesting or generating materials.`,
      metric: String(inFlight),
      metricLabel: 'Running',
      progress: ratioToPercent(inFlight, total),
      accent: 'sky',
    },
    {
      id: 'needs-attention',
      eyebrow: 'Pipeline Summary',
      title: 'Needs Input',
      description:
        total === 0
          ? 'Projects waiting on sources or recovery will surface here.'
          : `${needsAttention} projects still need sources or recovery before completion.`,
      metric: String(needsAttention),
      metricLabel: 'Pending',
      progress: ratioToPercent(needsAttention, total),
      accent: 'indigo',
    },
  ] as const;
}

function toTrainingCardViewModel(training: Training): TrainingCardViewModel {
  const cover = getTrainingCoverAsset(training.id);
  const sourceCount = training.sources.length;

  // TODO(api): Replace project-backed training cards with dedicated training/module entities once
  // assignment, module, and media endpoints exist in the backend.
  return {
    id: training.id,
    title: training.title,
    description: training.description,
    badgeLabel: trainingStatusToLabel(training.status),
    detailLabel: formatConnectedSourceLabel(sourceCount),
    moduleCountLabel: formatSourceCountLabel(sourceCount),
    progress: trainingStatusToProgress(training.status),
    accent: trainingStatusToAccent(training.status),
    imageUrl: cover.url,
    imageAlt: `${training.title} cover image placeholder: ${cover.alt}`,
    updatedAt: training.updatedAt,
  };
}

function ratioToPercent(numerator: number, denominator: number): number {
  if (denominator <= 0) return 0;
  return Math.round((numerator / denominator) * 100);
}
