import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { TitleCasePipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgIcon, provideIcons } from '@ng-icons/core';
import {
  lucideArrowLeft,
  lucideCalendar,
  lucideCheck,
  lucideChevronDown,
  lucideCircleAlert,
  lucideFileText,
  lucideFlag,
  lucideHeadphones,
  lucideImage,
  lucideLayoutDashboard,
  lucideLock,
  lucidePlay,
  lucideStar,
  lucideTrophy,
  lucideUsers,
  lucideX,
  lucideZap,
} from '@ng-icons/lucide';
import { HlmAlertImports } from '@app/ui/alert';
import { HlmBadgeImports } from '@app/ui/badge';
import { HlmButtonImports } from '@app/ui/button';
import { HlmCardImports } from '@app/ui/card';
import { HlmSkeletonImports } from '@app/ui/skeleton';
import { HlmSpinnerImports } from '@app/ui/spinner';
import { OrganizationFacade } from '../../services/organization.facade';
import { TrainingFacade } from '../../services/training.facade';
import { TrainingService } from '../../services/training.service';
import { ApiClient } from '../../services/api.client';
import type { TrainingAssignment, TrainingModule, Training } from '../../domain/training.types';

type ModuleNodeStatus = 'completed' | 'current' | 'locked';

interface ModuleNode {
  readonly module: TrainingModule;
  readonly index: number;
  readonly status: ModuleNodeStatus;
  readonly icon: string;
}

interface ModuleContent {
  readonly type: string;
  readonly text: string | null;
  readonly imageUrl: string | null;
  readonly audioUrl: string | null;
  readonly audioFormat: string | null;
}

const MODULE_ICON: Record<string, string> = {
  summary: 'lucideFileText',
  infographic: 'lucideImage',
  mindmap: 'lucideLayoutDashboard',
  audio: 'lucideHeadphones',
  video: 'lucidePlay',
  document: 'lucideFileText',
  quiz: 'lucideCheck',
};

@Component({
  selector: 'app-training-detail-page',
  standalone: true,
  imports: [
    TitleCasePipe,
    RouterLink,
    NgIcon,
    HlmAlertImports,
    HlmBadgeImports,
    HlmButtonImports,
    HlmCardImports,
    HlmSkeletonImports,
    HlmSpinnerImports,
  ],
  providers: [
    provideIcons({
      lucideArrowLeft,
      lucideCalendar,
      lucideCheck,
      lucideChevronDown,
      lucideCircleAlert,
      lucideFileText,
      lucideFlag,
      lucideHeadphones,
      lucideImage,
      lucideLayoutDashboard,
      lucideLock,
      lucidePlay,
      lucideStar,
      lucideTrophy,
      lucideUsers,
      lucideX,
      lucideZap,
    }),
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host {
      display: block;
    }

    .path-connector {
      width: 3px;
      background: repeating-linear-gradient(
        to bottom,
        var(--border) 0px,
        var(--border) 6px,
        transparent 6px,
        transparent 12px
      );
    }
    .path-connector-solid {
      width: 3px;
      background: var(--primary);
    }

    .node-completed {
      background: var(--primary);
      color: var(--primary-foreground);
    }
    .node-current {
      background: var(--background);
      border: 3px solid var(--primary);
      color: var(--primary);
      animation: pulse-ring 2s ease-in-out infinite;
    }
    .node-locked {
      background: var(--muted);
      color: var(--muted-foreground);
    }

    @keyframes pulse-ring {
      0%,
      100% {
        box-shadow: 0 0 0 0 rgba(59 130 246 / 0.4);
      }
      50% {
        box-shadow: 0 0 0 8px rgba(59 130 246 / 0);
      }
    }

    .streak-glow {
      background: linear-gradient(135deg, #f59e0b 0%, #ef4444 50%, #8b5cf6 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
  `,
  template: `
    <div class="mx-auto max-w-2xl space-y-6 pb-16">
      <header>
        <div class="mb-4 -ml-2">
          <a hlmBtn variant="ghost" size="sm" [routerLink]="backLink()">
            <ng-icon name="lucideArrowLeft" />
            Back to project
          </a>
        </div>
        @if (isLoading()) {
          <div class="space-y-3">
            <hlm-skeleton class="h-8 w-64" />
            <hlm-skeleton class="h-4 w-96" />
          </div>
        } @else if (!training()) {
          <div hlmAlert variant="destructive">
            <ng-icon hlmAlertIcon name="lucideCircleAlert" />
            <h4 hlmAlertTitle>Not Found</h4>
            <p hlmAlertDesc>{{ errorMessage() ?? 'Training not found.' }}</p>
          </div>
        }
      </header>

      @if (training(); as t) {
        <!-- Progress Hero -->
        <section
          hlmCard
          class="overflow-hidden border-0 bg-gradient-to-br from-primary/5 via-background to-primary/10 shadow-lg"
        >
          <div hlmCardContent class="p-6 sm:p-8">
            <div class="flex flex-col items-center gap-6 sm:flex-row sm:items-start">
              <div class="relative flex shrink-0 items-center justify-center">
                <svg width="120" height="120" viewBox="0 0 120 120" class="drop-shadow-lg">
                  <circle
                    cx="60"
                    cy="60"
                    r="52"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="8"
                    class="text-muted/40"
                  />
                  <circle
                    cx="60"
                    cy="60"
                    r="52"
                    fill="none"
                    stroke="url(#pg)"
                    stroke-width="8"
                    stroke-linecap="round"
                    [attr.stroke-dasharray]="circumference"
                    [attr.stroke-dashoffset]="progressOffset()"
                    transform="rotate(-90 60 60)"
                    class="transition-all duration-700"
                  />
                  <defs>
                    <linearGradient id="pg" x1="0" y1="0" x2="1" y2="1">
                      <stop offset="0%" stop-color="hsl(var(--primary))" />
                      <stop offset="100%" stop-color="hsl(262 83% 58%)" />
                    </linearGradient>
                  </defs>
                </svg>
                <div class="absolute inset-0 flex flex-col items-center justify-center">
                  <span class="text-3xl font-bold tracking-tight">{{ overallProgress() }}%</span>
                  <span
                    class="text-[0.65rem] font-semibold uppercase tracking-widest text-muted-foreground"
                    >complete</span
                  >
                </div>
              </div>

              <div class="flex-1 space-y-3 text-center sm:text-left">
                <div>
                  <h1 class="text-2xl font-bold tracking-tight">{{ t.title }}</h1>
                  @if (t.description) {
                    <p class="mt-1 text-sm text-muted-foreground">{{ t.description }}</p>
                  }
                </div>
                <div class="flex flex-wrap justify-center gap-4 sm:justify-start">
                  <div class="flex items-center gap-1.5 text-sm">
                    <ng-icon name="lucideZap" class="text-amber-500" />
                    <span class="font-semibold"
                      >{{ completedModuleCount() }}/{{ modules().length }}</span
                    >
                    <span class="text-muted-foreground">modules</span>
                  </div>
                  <div class="flex items-center gap-1.5 text-sm">
                    <ng-icon name="lucideUsers" class="text-blue-500" />
                    <span class="font-semibold">{{ assignments().length }}</span>
                    <span class="text-muted-foreground">assigned</span>
                  </div>
                  @if (dueLabel()) {
                    <div class="flex items-center gap-1.5 text-sm">
                      <ng-icon name="lucideCalendar" class="text-rose-500" />
                      <span class="text-muted-foreground">Due {{ dueLabel() }}</span>
                    </div>
                  }
                </div>
                @if (modules().length > 0) {
                  <div class="space-y-1">
                    <div class="flex items-center justify-between text-xs">
                      <span class="font-semibold streak-glow"
                        >{{ completedModuleCount() * 100 }} XP earned</span
                      >
                      <span class="text-muted-foreground"
                        >{{ modules().length * 100 }} XP total</span
                      >
                    </div>
                    <div class="h-2.5 w-full overflow-hidden rounded-full bg-muted/60">
                      <div
                        class="h-full rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-rose-500 transition-all duration-700"
                        [style.width.%]="overallProgress()"
                      ></div>
                    </div>
                  </div>
                }
              </div>
            </div>
          </div>
        </section>

        <!-- Active Module Content Viewer -->
        @if (activeModule()) {
          <section hlmCard class="overflow-hidden border-primary/30 shadow-lg">
            <div class="flex items-center justify-between border-b px-5 py-3">
              <div class="flex items-center gap-2">
                <ng-icon [name]="moduleIcon(activeModule()!.moduleType)" class="text-primary" />
                <h3 class="font-semibold">{{ activeModule()!.title }}</h3>
                <span hlmBadge variant="outline" class="text-xs">{{
                  activeModule()!.moduleType | titlecase
                }}</span>
              </div>
              <button hlmBtn variant="ghost" size="icon-sm" (click)="closeModule()">
                <ng-icon name="lucideX" />
              </button>
            </div>
            <div hlmCardContent class="p-5">
              @if (contentLoading()) {
                <div class="flex flex-col items-center gap-3 py-8">
                  <hlm-spinner />
                  <p class="text-sm text-muted-foreground">Loading module content...</p>
                </div>
              } @else if (activeContent()) {
                @switch (activeContent()!.type) {
                  @case ('summary') {
                    <div class="prose prose-sm max-w-none dark:prose-invert">
                      <p class="whitespace-pre-wrap leading-7">{{ activeContent()!.text }}</p>
                    </div>
                  }
                  @case ('infographic') {
                    <div class="space-y-4">
                      @if (activeContent()!.imageUrl) {
                        <img
                          [src]="activeContent()!.imageUrl"
                          alt="Infographic"
                          class="w-full rounded-xl"
                        />
                      }
                      @if (activeContent()!.text) {
                        <p class="text-sm text-muted-foreground whitespace-pre-wrap">
                          {{ activeContent()!.text }}
                        </p>
                      }
                    </div>
                  }
                  @case ('mindmap') {
                    <div class="rounded-xl border bg-muted/30 p-4">
                      <pre class="text-sm overflow-x-auto whitespace-pre-wrap">{{
                        activeContent()!.text
                      }}</pre>
                    </div>
                  }
                  @case ('audio') {
                    <div class="space-y-4">
                      @if (activeContent()!.audioUrl) {
                        <audio controls class="w-full" [src]="activeContent()!.audioUrl">
                          Your browser does not support audio playback.
                        </audio>
                      }
                      @if (activeContent()!.text) {
                        <details class="rounded-xl border p-4">
                          <summary class="cursor-pointer text-sm font-medium">
                            Narration Script
                          </summary>
                          <p class="mt-3 text-sm text-muted-foreground whitespace-pre-wrap">
                            {{ activeContent()!.text }}
                          </p>
                        </details>
                      }
                    </div>
                  }
                  @case ('video') {
                    <div
                      class="flex aspect-video items-center justify-center rounded-xl border border-dashed bg-muted/30"
                    >
                      <div class="space-y-2 text-center">
                        <ng-icon name="lucidePlay" class="text-3xl text-muted-foreground" />
                        <p class="text-sm text-muted-foreground">
                          Video playback is not yet available.
                        </p>
                      </div>
                    </div>
                  }
                  @default {
                    <p class="py-4 text-center text-sm text-muted-foreground">
                      Content viewer for "{{ activeContent()!.type }}" modules is not implemented
                      yet.
                    </p>
                  }
                }

                <!-- Complete button -->
                <div class="mt-6 flex justify-center">
                  <button
                    hlmBtn
                    size="lg"
                    class="w-full sm:w-auto"
                    [disabled]="isCompleting()"
                    (click)="completeModule()"
                  >
                    @if (isCompleting()) {
                      <hlm-spinner class="mr-2" />
                      Saving...
                    } @else {
                      <ng-icon name="lucideCheck" class="mr-1" />
                      Complete Module (+100 XP)
                    }
                  </button>
                </div>
              } @else {
                <p class="py-4 text-center text-sm text-muted-foreground">
                  No content available for this module yet.
                </p>
              }
            </div>
          </section>
        }

        <!-- Learning Path -->
        <section class="px-4">
          <h2 class="mb-6 text-center text-lg font-semibold tracking-tight">Learning Path</h2>
          @if (modulesLoading()) {
            <div class="flex flex-col items-center gap-4">
              @for (_ of skeletonRows; track $index) {
                <hlm-skeleton class="h-16 w-16 rounded-full" />
                <hlm-skeleton class="h-8 w-1 rounded" />
              }
            </div>
          } @else if (moduleNodes().length === 0) {
            <p class="py-8 text-center text-sm text-muted-foreground">No modules configured yet.</p>
          } @else {
            <div class="flex flex-col items-center">
              <div
                class="mb-2 flex h-10 w-10 items-center justify-center rounded-full bg-green-500 text-white shadow-md"
              >
                <ng-icon name="lucideFlag" />
              </div>
              @for (node of moduleNodes(); track node.module.id; let last = $last) {
                <div
                  class="h-10"
                  [class.path-connector-solid]="node.status === 'completed'"
                  [class.path-connector]="node.status !== 'completed'"
                ></div>
                <div
                  class="flex w-full max-w-md items-center gap-4"
                  [class.flex-row]="node.index % 2 === 0"
                  [class.flex-row-reverse]="node.index % 2 !== 0"
                >
                  <button
                    type="button"
                    class="relative flex h-16 w-16 shrink-0 items-center justify-center rounded-full transition-transform hover:scale-110"
                    [class.node-completed]="node.status === 'completed'"
                    [class.node-current]="node.status === 'current'"
                    [class.node-locked]="node.status === 'locked'"
                    [disabled]="node.status === 'locked'"
                    (click)="openModule(node)"
                  >
                    @if (node.status === 'completed') {
                      <ng-icon name="lucideCheck" class="text-xl" />
                    } @else if (node.status === 'locked') {
                      <ng-icon name="lucideLock" class="text-lg" />
                    } @else {
                      <ng-icon [name]="node.icon" class="text-xl" />
                    }
                    @if (node.status === 'completed') {
                      <span
                        class="absolute -right-1 -top-1 flex h-6 w-6 items-center justify-center rounded-full bg-amber-400 text-amber-900 shadow"
                      >
                        <ng-icon name="lucideStar" class="text-xs" />
                      </span>
                    }
                  </button>
                  <div
                    class="flex-1 rounded-xl border p-3 transition-colors cursor-pointer"
                    role="button"
                    [tabindex]="node.status === 'locked' ? -1 : 0"
                    [class.border-primary/30]="node.status === 'current' || isActiveNode(node)"
                    [class.bg-primary/5]="node.status === 'current' || isActiveNode(node)"
                    [class.border-border]="node.status !== 'current' && !isActiveNode(node)"
                    (click)="openModule(node)"
                    (keydown.enter)="openModule(node)"
                    (keydown.space)="openModule(node); $event.preventDefault()"
                  >
                    <div class="flex items-center justify-between gap-2">
                      <div class="min-w-0">
                        <p
                          class="text-sm font-semibold truncate"
                          [class.text-muted-foreground]="node.status === 'locked'"
                          [class.line-through]="node.status === 'completed'"
                        >
                          {{ node.module.title }}
                        </p>
                        <p class="text-xs text-muted-foreground">
                          {{ node.module.moduleType | titlecase }}
                          @if (node.module.estimatedDurationMinutes) {
                            · {{ node.module.estimatedDurationMinutes }} min
                          }
                        </p>
                      </div>
                      @if (node.status === 'completed') {
                        <span class="text-xs font-bold text-green-600">+100 XP</span>
                      } @else if (node.status === 'current') {
                        <button
                          hlmBtn
                          size="sm"
                          class="shrink-0"
                          (click)="openModule(node); $event.stopPropagation()"
                        >
                          Start
                        </button>
                      }
                    </div>
                  </div>
                </div>
                @if (last) {
                  <div
                    class="h-10"
                    [class.path-connector-solid]="node.status === 'completed'"
                    [class.path-connector]="node.status !== 'completed'"
                  ></div>
                  <div
                    class="flex h-14 w-14 items-center justify-center rounded-full shadow-lg transition-all"
                    [class.bg-amber-400]="overallProgress() >= 100"
                    [class.text-amber-900]="overallProgress() >= 100"
                    [class.bg-muted]="overallProgress() < 100"
                    [class.text-muted-foreground]="overallProgress() < 100"
                  >
                    <ng-icon name="lucideTrophy" class="text-2xl" />
                  </div>
                  @if (overallProgress() >= 100) {
                    <p class="mt-2 text-center text-sm font-bold streak-glow">Training Complete!</p>
                  } @else {
                    <p class="mt-2 text-center text-xs text-muted-foreground">
                      {{ modules().length - completedModuleCount() }} module{{
                        modules().length - completedModuleCount() !== 1 ? 's' : ''
                      }}
                      remaining
                    </p>
                  }
                }
              }
            </div>
          }
        </section>

        <!-- Learners -->
        @if (assignments().length > 0) {
          <section hlmCard>
            <div hlmCardHeader>
              <h2 hlmCardTitle><ng-icon name="lucideUsers" class="inline mr-1" /> Learners</h2>
            </div>
            <div hlmCardContent>
              @if (assignmentsLoading()) {
                <div class="space-y-2">
                  @for (_ of skeletonRows; track $index) {
                    <hlm-skeleton class="h-10 w-full" />
                  }
                </div>
              } @else {
                <div class="space-y-3">
                  @for (a of assignments(); track a.id) {
                    <div class="flex items-center gap-3 rounded-lg border p-3">
                      @if (a.avatarUrl) {
                        <img
                          [src]="a.avatarUrl"
                          [alt]="a.displayName"
                          class="h-9 w-9 rounded-full object-cover"
                        />
                      } @else {
                        <div
                          class="flex h-9 w-9 items-center justify-center rounded-full bg-muted text-xs font-bold uppercase"
                        >
                          {{ (a.displayName || a.userId).charAt(0) }}
                        </div>
                      }
                      <div class="flex-1 min-w-0">
                        <div class="flex items-center justify-between gap-2">
                          <p class="text-sm font-medium truncate">
                            {{ a.displayName || a.userId }}
                          </p>
                          <span
                            class="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium"
                            [class]="assignmentStatusClass(a.status)"
                            >{{ a.status }}</span
                          >
                        </div>
                        <div class="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-muted/60">
                          <div
                            class="h-full rounded-full bg-gradient-to-r from-blue-400 to-indigo-500 transition-all duration-500"
                            [style.width.%]="a.progressPct"
                          ></div>
                        </div>
                      </div>
                      <span class="text-sm font-bold tabular-nums">{{ a.progressPct }}%</span>
                    </div>
                  }
                </div>
              }
            </div>
          </section>
        }
      }
    </div>
  `,
})
export class TrainingDetailPage implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly orgFacade = inject(OrganizationFacade);
  private readonly trainingFacade = inject(TrainingFacade);
  private readonly trainingService = inject(TrainingService);
  private readonly api = inject(ApiClient);

  protected readonly circumference = 2 * Math.PI * 52;
  protected readonly skeletonRows = Array.from({ length: 4 });

  private readonly trainingId = computed(
    () => this.route.snapshot.paramMap.get('trainingId') ?? '',
  );
  private readonly overview = computed(() =>
    this.trainingFacade.trainingOverview(this.trainingId()),
  );

  protected readonly isLoading = computed(() =>
    this.trainingFacade.trainingOverviewLoading(this.trainingId()),
  );
  protected readonly errorMessage = computed(
    () => this.trainingFacade.trainingOverviewError(this.trainingId())?.message ?? null,
  );
  protected readonly training = computed<Training | null>(() => this.overview()?.training ?? null);
  protected readonly modules = computed<readonly TrainingModule[]>(
    () => this.overview()?.modules ?? [],
  );
  protected readonly viewerAssignment = computed<TrainingAssignment | null>(
    () => this.overview()?.viewerAssignment ?? null,
  );
  protected readonly assignments = computed<readonly TrainingAssignment[]>(() => {
    const overview = this.overview();
    if (!overview) return [];
    if (this.orgFacade.isAdmin()) {
      return overview.assignments;
    }
    return overview.viewerAssignment ? [overview.viewerAssignment] : [];
  });
  protected readonly viewerProgress = computed(() => this.overview()?.viewerProgress ?? []);
  protected readonly modulesLoading = this.isLoading;
  protected readonly assignmentsLoading = this.isLoading;

  // Module viewer state
  protected readonly activeModule = signal<TrainingModule | null>(null);
  protected readonly activeContent = signal<ModuleContent | null>(null);
  protected readonly contentLoading = signal(false);
  protected readonly isCompleting = signal(false);
  protected readonly backLink = computed(() => {
    const orgSlug = this.orgFacade.activeOrgSlug();
    const projectId = this.route.snapshot.paramMap.get('projectId') ?? '';
    return `/${orgSlug}/projects/${projectId}`;
  });

  protected readonly completedIds = computed<ReadonlySet<string>>(
    () =>
      new Set(
        this.viewerProgress()
          .filter((progress) => progress.status === 'completed')
          .map((progress) => progress.moduleId),
      ),
  );
  protected readonly completedModuleCount = computed(() => this.completedIds().size);

  protected readonly overallProgress = computed(() => {
    const total = this.modules().length;
    if (total === 0) return 0;
    return Math.round((this.completedModuleCount() / total) * 100);
  });

  protected readonly progressOffset = computed(
    () => this.circumference * (1 - this.overallProgress() / 100),
  );

  protected readonly dueLabel = computed(() => {
    const withDue = this.assignments().filter((x) => x.dueDate);
    if (withDue.length === 0) return null;
    const earliest = withDue.reduce((min, x) => (x.dueDate! < min.dueDate! ? x : min));
    return this.formatDate(earliest.dueDate!);
  });

  protected readonly moduleNodes = computed<ModuleNode[]>(() => {
    const mods = this.modules();
    const done = this.completedIds();
    // Find the index of the first non-completed module
    let firstIncompleteIndex = mods.length;
    for (let i = 0; i < mods.length; i++) {
      if (!done.has(mods[i].id)) {
        firstIncompleteIndex = i;
        break;
      }
    }
    return mods.map((mod, i) => {
      let status: ModuleNodeStatus;
      if (done.has(mod.id)) {
        status = 'completed';
      } else if (i === firstIncompleteIndex) {
        status = 'current';
      } else {
        status = 'locked';
      }
      return {
        module: mod,
        index: i,
        status,
        icon: MODULE_ICON[mod.moduleType] ?? 'lucideFileText',
      };
    });
  });

  private get myAssignment(): TrainingAssignment | null {
    return this.viewerAssignment();
  }

  async ngOnInit(): Promise<void> {
    const trainingId = this.trainingId();
    if (!trainingId) {
      return;
    }
    await this.trainingFacade.ensureTrainingOverview(trainingId);
  }

  protected moduleIcon(type: string): string {
    return MODULE_ICON[type] ?? 'lucideFileText';
  }

  protected isActiveNode(node: ModuleNode): boolean {
    return this.activeModule()?.id === node.module.id;
  }

  protected async openModule(node: ModuleNode): Promise<void> {
    if (node.status === 'locked') return;

    const mod = node.module;
    this.activeModule.set(mod);
    this.activeContent.set(null);
    this.contentLoading.set(true);

    const projectId = this.training()?.projectId;
    if (!projectId) {
      this.contentLoading.set(false);
      return;
    }

    const content = await this.fetchModuleContent(mod.moduleType, projectId);
    this.contentLoading.set(false);
    this.activeContent.set(content);

    // Scroll the content viewer into view
    setTimeout(() => {
      document
        .querySelector('app-training-detail-page section[hlmCard].border-primary\\/30')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 50);
  }

  protected closeModule(): void {
    this.activeModule.set(null);
    this.activeContent.set(null);
  }

  protected async completeModule(): Promise<void> {
    const mod = this.activeModule();
    const assignment = this.myAssignment;
    if (!mod || !assignment) return;

    this.isCompleting.set(true);

    const result = await this.trainingService.updateProgress(assignment.id, mod.id, {
      status: 'completed',
      progressPct: 100,
    });

    this.isCompleting.set(false);

    if (!result.errorMessage) {
      await this.trainingFacade.ensureTrainingOverview(this.trainingId(), { force: true });
      this.activeModule.set(null);
      this.activeContent.set(null);
    }
  }

  private async fetchModuleContent(type: string, projectId: string): Promise<ModuleContent | null> {
    switch (type) {
      case 'summary': {
        const r = await this.api.get<{ content: string | null }>(
          `/api/v1/summarization/${projectId}`,
        );
        return r.data
          ? { type, text: r.data.content, imageUrl: null, audioUrl: null, audioFormat: null }
          : null;
      }
      case 'infographic': {
        const r = await this.api.get<{ image_url: string | null; infographic_text: string | null }>(
          `/api/v1/infographics/${projectId}`,
        );
        return r.data
          ? {
              type,
              text: r.data.infographic_text,
              imageUrl: r.data.image_url,
              audioUrl: null,
              audioFormat: null,
            }
          : null;
      }
      case 'mindmap': {
        const r = await this.api.get<{ mermaid: string | null }>(`/api/v1/mindmap/${projectId}`);
        return r.data
          ? { type, text: r.data.mermaid, imageUrl: null, audioUrl: null, audioFormat: null }
          : null;
      }
      case 'audio': {
        const r = await this.api.get<{
          audio_url: string | null;
          script: string | null;
          format: string;
        }>(`/api/v1/tts/${projectId}`);
        return r.data
          ? {
              type,
              text: r.data.script,
              imageUrl: null,
              audioUrl: r.data.audio_url,
              audioFormat: r.data.format,
            }
          : null;
      }
      case 'video':
        return { type, text: null, imageUrl: null, audioUrl: null, audioFormat: null };
      default:
        return { type, text: null, imageUrl: null, audioUrl: null, audioFormat: null };
    }
  }

  protected assignmentStatusClass(status: string): string {
    const classes: Record<string, string> = {
      assigned: 'bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300',
      in_progress: 'bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300',
      completed: 'bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300',
    };
    return classes[status] ?? 'bg-gray-100 text-gray-700';
  }

  protected formatDate(iso: string): string {
    const ts = Date.parse(iso);
    if (Number.isNaN(ts)) return '';
    return new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    }).format(ts);
  }
}
