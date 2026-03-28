export type DashboardAccentTone = 'ocean' | 'sky' | 'indigo' | 'cyan';
export type DashboardBadgeVariant = 'default' | 'secondary' | 'outline' | 'destructive';

export interface DashboardSummaryStatViewModel {
  readonly label: string;
  readonly value: string;
}

export interface DashboardLearnerSnapshotViewModel {
  readonly id: string;
  readonly displayName: string;
  readonly email: string;
  readonly avatarUrl: string | null;
  readonly progress: number;
  readonly assignmentLabel: string;
  readonly focusLabel: string;
  readonly statusLabel: string;
  readonly statusVariant: DashboardBadgeVariant;
}

export interface DashboardSummaryCardViewModel {
  readonly id: string;
  readonly eyebrow: string;
  readonly title: string;
  readonly description: string;
  readonly metric: string;
  readonly metricLabel: string;
  readonly progressLabel: string;
  readonly progress: number;
  readonly accent: DashboardAccentTone;
  readonly supportingStats: readonly DashboardSummaryStatViewModel[];
  readonly learnerSnapshots?: readonly DashboardLearnerSnapshotViewModel[];
  readonly emptyStateDescription?: string;
}
