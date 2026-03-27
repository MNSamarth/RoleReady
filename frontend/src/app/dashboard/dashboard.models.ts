export type DashboardAccentTone = 'ocean' | 'sky' | 'indigo' | 'cyan';
export type DashboardSortOption = 'recent' | 'progress-desc' | 'progress-asc';

export interface DashboardSummaryCardViewModel {
  readonly id: string;
  readonly eyebrow: string;
  readonly title: string;
  readonly description: string;
  readonly metric: string;
  readonly metricLabel: string;
  readonly progress: number;
  readonly accent: DashboardAccentTone;
}

export interface TrainingCardViewModel {
  readonly id: string;
  readonly title: string;
  readonly description: string | null;
  readonly badgeLabel: string;
  readonly detailLabel: string;
  readonly moduleCountLabel: string;
  readonly progress: number;
  readonly accent: DashboardAccentTone;
  readonly imageUrl: string;
  readonly imageAlt: string;
  readonly updatedAt: string;
}

export interface DashboardEmptyStateViewModel {
  readonly title: string;
  readonly description: string;
}

export interface DashboardSortOptionViewModel {
  readonly value: DashboardSortOption;
  readonly label: string;
}

export const DEFAULT_VISIBLE_INTERN_TRAININGS = 4;

export const DASHBOARD_SORT_OPTIONS: readonly DashboardSortOptionViewModel[] = [
  { value: 'recent', label: 'Recently Updated' },
  { value: 'progress-desc', label: 'Progress (descending)' },
  { value: 'progress-asc', label: 'Progress (ascending)' },
] as const;

export const MANAGER_EMPTY_STATE: DashboardEmptyStateViewModel = {
  title: 'No project-backed training flows yet',
  description:
    'Create a project and attach at least one source so the training pipeline can start producing assets.',
};

export const IN_PROGRESS_EMPTY_STATE: DashboardEmptyStateViewModel = {
  title: 'No in-progress trainings match your filters',
  description:
    'Clear the search query or add more project sources to expand the active training queue.',
};

export const COMPLETED_EMPTY_STATE: DashboardEmptyStateViewModel = {
  title: 'No completed trainings yet',
  description:
    'Completed projects will appear here after ingestion and asset generation finish successfully.',
};

export const INVITED_EMPTY_STATE: DashboardEmptyStateViewModel = {
  title: 'Training invites are not wired yet',
  description:
    'TODO(api): replace this placeholder with assignment and invitation data once dedicated training endpoints exist.',
};
