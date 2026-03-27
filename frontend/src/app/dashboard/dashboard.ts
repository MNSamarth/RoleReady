import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  effect,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { NgIcon, provideIcons } from '@ng-icons/core';
import {
  lucideCheck,
  lucideCircleAlert,
  lucideCopy,
  lucideEllipsis,
  lucideMail,
  lucidePencil,
  lucidePlay,
  lucidePlus,
  lucideSearch,
  lucideVideo,
  lucideX,
} from '@ng-icons/lucide';
import { BrnSelectImports } from '@spartan-ng/brain/select';
import { HlmAlertImports } from '@app/ui/alert';
import { HlmButtonImports } from '@app/ui/button';
import { HlmCardImports } from '@app/ui/card';
import { HlmDialogImports } from '@app/ui/dialog';
import { HlmDropdownMenuImports } from '@app/ui/dropdown-menu';
import { HlmEmptyImports } from '@app/ui/empty';
import { HlmInputImports } from '@app/ui/input';
import { HlmSelectImports } from '@app/ui/select';
import { HlmSkeletonImports } from '@app/ui/skeleton';
import { HlmTabsImports } from '@app/ui/tabs';
import { OrganizationFacade } from '../services/organization.facade';
import { DashboardFacade } from '../services/dashboard.facade';
import {
  COMPLETED_EMPTY_STATE,
  DASHBOARD_SORT_OPTIONS,
  DEFAULT_VISIBLE_INTERN_TRAININGS,
  IN_PROGRESS_EMPTY_STATE,
  INVITED_EMPTY_STATE,
  MANAGER_EMPTY_STATE,
  type DashboardAccentTone,
  type DashboardSortOption,
  type DashboardSortOptionViewModel,
  type TrainingCardViewModel,
} from './dashboard.models';
import { AccentProgressBar } from '../shared/ui/accent-progress-bar';

type TabKey = 'inprogress' | 'completed' | 'invited';
type DialogState = 'open' | 'closed';

@Component({
  selector: 'app-dashboard',
  imports: [
    FormsModule,
    NgIcon,
    BrnSelectImports,
    HlmAlertImports,
    HlmButtonImports,
    HlmCardImports,
    HlmDialogImports,
    HlmDropdownMenuImports,
    HlmEmptyImports,
    HlmInputImports,
    HlmSelectImports,
    HlmSkeletonImports,
    HlmTabsImports,
    AccentProgressBar,
  ],
  providers: [
    provideIcons({
      lucideCheck,
      lucideCircleAlert,
      lucideCopy,
      lucideEllipsis,
      lucideMail,
      lucidePencil,
      lucidePlay,
      lucidePlus,
      lucideSearch,
      lucideVideo,
      lucideX,
    }),
  ],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Dashboard {
  protected readonly dashboardFacade = inject(DashboardFacade);
  protected readonly orgFacade = inject(OrganizationFacade);

  private readonly overallDonut = viewChild<ElementRef<HTMLDivElement>>('overallDonut');

  protected readonly activeTab = signal<TabKey>('inprogress');
  protected readonly sortOption = signal<DashboardSortOption>('recent');
  protected readonly searchQuery = signal('');
  protected readonly viewAllExpanded = signal(false);
  protected readonly previewTraining = signal<TrainingCardViewModel | null>(null);

  protected readonly sortOptions: readonly DashboardSortOptionViewModel[] = DASHBOARD_SORT_OPTIONS;
  protected readonly managerEmptyState = MANAGER_EMPTY_STATE;
  protected readonly inProgressEmptyState = IN_PROGRESS_EMPTY_STATE;
  protected readonly completedEmptyState = COMPLETED_EMPTY_STATE;
  protected readonly invitedEmptyState = INVITED_EMPTY_STATE;
  protected readonly summaryCards = this.dashboardFacade.managerSummaryCards;
  protected readonly overallProgress = this.dashboardFacade.overallProgress;
  protected readonly dashboardError = this.dashboardFacade.errorMessage;
  protected readonly isLoading = this.dashboardFacade.isLoading;
  protected readonly summarySkeletons = Array.from({ length: 3 });
  protected readonly trainingSkeletons = Array.from({ length: 4 });

  protected readonly managerTrainings = computed(() =>
    this.filterAndSortTrainings(this.dashboardFacade.managerTrainings()),
  );
  protected readonly inProgressInternTrainings = computed(() =>
    this.filterAndSortTrainings(this.dashboardFacade.internInProgressTrainings()),
  );
  protected readonly completedInternTrainings = computed(() =>
    this.filterAndSortTrainings(this.dashboardFacade.internCompletedTrainings()),
  );
  protected readonly activeInternTrainings = computed(() => {
    switch (this.activeTab()) {
      case 'completed':
        return this.completedInternTrainings();
      case 'invited':
        return [];
      default:
        return this.inProgressInternTrainings();
    }
  });
  protected readonly hasManagerTrainings = computed(() => this.managerTrainings().length > 0);
  protected readonly hasAdditionalInternTrainings = computed(
    () => this.activeInternTrainings().length > DEFAULT_VISIBLE_INTERN_TRAININGS,
  );
  protected readonly visibleInternTrainings = computed(() => {
    const trainings = this.activeInternTrainings();
    return this.viewAllExpanded()
      ? trainings
      : trainings.slice(0, DEFAULT_VISIBLE_INTERN_TRAININGS);
  });

  constructor() {
    effect(() => {
      if (this.orgFacade.isAdmin()) {
        return;
      }

      const overallDonut = this.overallDonut();
      if (!overallDonut) return;

      this.renderFullDonut(overallDonut, this.overallProgress(), 'ocean');
    });
  }

  protected activateTab(tab: string): void {
    if (!isTabKey(tab)) return;
    this.activeTab.set(tab);
    this.viewAllExpanded.set(false);
  }

  protected setSortOption(option: string): void {
    if (!isSortOption(option)) return;
    this.sortOption.set(option);
  }

  protected updateSearchQuery(query: string): void {
    this.searchQuery.set(query);
  }

  protected toggleViewAll(): void {
    this.viewAllExpanded.update((expanded) => !expanded);
  }

  protected openPreview(training: TrainingCardViewModel): void {
    this.previewTraining.set(training);
  }

  protected resumeTraining(): void {
    const nextTraining = this.inProgressInternTrainings()[0];
    if (!nextTraining) return;
    this.openPreview(nextTraining);
  }

  protected handlePreviewStateChange(state: DialogState): void {
    if (state === 'closed') {
      this.previewTraining.set(null);
    }
  }

  private filterAndSortTrainings(
    trainings: readonly TrainingCardViewModel[],
  ): TrainingCardViewModel[] {
    const query = this.searchQuery().trim().toLowerCase();
    const filteredTrainings =
      query.length === 0
        ? [...trainings]
        : trainings.filter((training) => this.matchesQuery(training, query));

    return filteredTrainings.sort((left, right) => {
      switch (this.sortOption()) {
        case 'progress-desc':
          return right.progress - left.progress;
        case 'progress-asc':
          return left.progress - right.progress;
        default:
          return Date.parse(right.updatedAt) - Date.parse(left.updatedAt);
      }
    });
  }

  private matchesQuery(training: TrainingCardViewModel, query: string): boolean {
    return [training.title, training.badgeLabel, training.detailLabel, training.description ?? '']
      .map((value) => value.toLowerCase())
      .some((value) => value.includes(query));
  }

  private renderFullDonut(
    element: ElementRef<HTMLDivElement>,
    percent: number,
    tone: DashboardAccentTone,
  ): void {
    const size = 80;
    const stroke = 8;
    const radius = (size - stroke) / 2;
    const circumference = 2 * Math.PI * radius;
    const offset = circumference * (1 - percent / 100);
    const gradientId = `g-full-${tone}`;

    element.nativeElement.innerHTML = `
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true">
        <defs>
          <linearGradient id="${gradientId}" x1="0" x2="1">
            <stop offset="0%" style="stop-color: var(--dashboard-accent-${tone}-start)" />
            <stop offset="100%" style="stop-color: var(--dashboard-accent-${tone}-end)" />
          </linearGradient>
        </defs>
        <g transform="rotate(-90 ${size / 2} ${size / 2})">
          <circle
            cx="${size / 2}"
            cy="${size / 2}"
            r="${radius}"
            fill="none"
            stroke-width="${stroke}"
            style="stroke: var(--dashboard-donut-track)"
          />
          <circle
            cx="${size / 2}"
            cy="${size / 2}"
            r="${radius}"
            fill="none"
            stroke="url(#${gradientId})"
            stroke-dasharray="${circumference}"
            stroke-dashoffset="${offset}"
            stroke-linecap="round"
            stroke-width="${stroke}"
          />
        </g>
      </svg>
    `;
  }
}

function isTabKey(value: string): value is TabKey {
  return value === 'inprogress' || value === 'completed' || value === 'invited';
}

function isSortOption(value: string): value is DashboardSortOption {
  return value === 'recent' || value === 'progress-desc' || value === 'progress-asc';
}
