import { computed, effect, inject, Injectable, signal } from '@angular/core';
import {
  toTrainingCardViewModel,
  type TrainingCardViewModel,
} from '../domain/training-presentation';
import type { DashboardSummaryCardViewModel } from '../dashboard/dashboard.models';
import { OrganizationFacade } from './organization.facade';
import { ProjectFacade } from './project.facade';
import { TrainingFacade } from './training.facade';

@Injectable({ providedIn: 'root' })
export class DashboardFacade {
  private readonly orgFacade = inject(OrganizationFacade);
  private readonly projectFacade = inject(ProjectFacade);
  private readonly trainingFacade = inject(TrainingFacade);
  private readonly memberLoadError = signal<string | null>(null);
  private readonly projectLoadError = signal<string | null>(null);

  readonly trainings = this.trainingFacade.organizationTrainings;
  readonly projects = this.projectFacade.projects;
  readonly isLoading = computed(
    () =>
      this.trainingFacade.organizationTrainingsLoading() ||
      (this.orgFacade.isAdmin() &&
        (this.orgFacade.membersLoading() || this.projectFacade.isLoading())),
  );
  readonly errorMessage = computed(
    () =>
      this.trainingFacade.organizationTrainingsError()?.message ??
      this.memberLoadError() ??
      this.projectLoadError() ??
      this.orgFacade.errorMessage(),
  );
  readonly managerSummaryCards = computed(() =>
    buildManagerSummaryCards(
      this.orgFacade.members().length,
      this.trainings().length,
      this.projects().length,
    ),
  );
  readonly managerTrainings = computed<readonly TrainingCardViewModel[]>(() =>
    this.trainings().map((training) => toTrainingCardViewModel(training, 'admin')),
  );
  readonly internInProgressTrainings = computed<readonly TrainingCardViewModel[]>(() =>
    this.trainings()
      .filter(
        (training) => training.viewerAssignmentStatus !== null && training.status !== 'archived',
      )
      .map((training) => toTrainingCardViewModel(training, 'member')),
  );
  readonly internCompletedTrainings = computed<readonly TrainingCardViewModel[]>(() =>
    this.trainings()
      .filter(
        (training) =>
          training.viewerAssignmentStatus === 'completed' || training.status === 'archived',
      )
      .map((training) => toTrainingCardViewModel(training, 'member')),
  );
  readonly overallProgress = computed(() => {
    const summaries = this.trainings();
    if (summaries.length === 0) return 0;

    if (this.orgFacade.isAdmin()) {
      return averagePercent(summaries.map((summary) => summary.averageProgressPct));
    }

    const assignedTrainings = summaries.filter((summary) => summary.viewerProgressPct !== null);
    if (assignedTrainings.length === 0) return 0;
    return averagePercent(assignedTrainings.map((summary) => summary.viewerProgressPct ?? 0));
  });

  constructor() {
    effect(() => {
      if (!this.orgFacade.isAdmin() || !this.orgFacade.activeOrgId()) {
        this.memberLoadError.set(null);
        this.projectLoadError.set(null);
        return;
      }

      void this.loadAdminDashboardData();
    });
  }

  private async loadAdminDashboardData(): Promise<void> {
    const [memberError, projectError] = await Promise.all([
      this.orgFacade.loadMembers(),
      this.projectFacade.loadProjects(),
    ]);

    this.memberLoadError.set(memberError?.message ?? null);
    this.projectLoadError.set(projectError?.message ?? null);
  }
}

function buildManagerSummaryCards(
  memberCount: number,
  trainingCount: number,
  projectCount: number,
): readonly DashboardSummaryCardViewModel[] {
  return [
    {
      id: 'member-count',
      eyebrow: 'Organization',
      title: 'Members',
      description: 'Current organization members.',
      metric: String(memberCount),
      metricLabel: 'Members',
      progressLabel: 'Members',
      progress: 0,
      accent: 'ocean',
      supportingStats: [],
    },
    {
      id: 'training-count',
      eyebrow: 'Training Library',
      title: 'Trainings',
      description: 'Current training count.',
      metric: String(trainingCount),
      metricLabel: 'Trainings',
      progressLabel: 'Trainings',
      progress: 0,
      accent: 'sky',
      supportingStats: [],
    },
    {
      id: 'project-count',
      eyebrow: 'Project Portfolio',
      title: 'Projects',
      description: 'Current project count.',
      metric: String(projectCount),
      metricLabel: 'Projects',
      progressLabel: 'Projects',
      progress: 0,
      accent: 'indigo',
      supportingStats: [],
    },
  ] as const;
}

function averagePercent(values: readonly number[]): number {
  if (values.length === 0) return 0;
  return Math.round(values.reduce((sum, value) => sum + value, 0) / values.length);
}
