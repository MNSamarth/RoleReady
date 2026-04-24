import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnDestroy,
  OnInit,
  signal,
} from '@angular/core';
import { DecimalPipe, TitleCasePipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgIcon, provideIcons } from '@ng-icons/core';
import {
  lucideArrowLeft,
  lucideCalendar,
  lucideCheck,
  lucideChevronDown,
  lucideCircleAlert,
  lucideCrown,
  lucideFileText,
  lucideFlag,
  lucideFlame,
  lucideHeadphones,
  lucideImage,
  lucideLayoutDashboard,
  lucideLock,
  lucideMedal,
  lucidePlay,
  lucideShield,
  lucideStar,
  lucideTarget,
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
import { GamificationFacade } from '../../services/gamification.facade';
import { LearningSessionService } from '../../shared/learning/learning-session.service';
import { MediaTracker } from '../../shared/learning/media-tracker';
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
  readonly videoUrl: string | null;
}

interface RankedLearner {
  readonly rank: number;
  readonly displayName: string;
  readonly avatarUrl: string | null;
  readonly progressPct: number;
  readonly status: string;
  readonly isViewer: boolean;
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

const RANK_ICON: Record<number, string> = {
  1: 'lucideCrown',
  2: 'lucideMedal',
  3: 'lucideShield',
};

@Component({
  selector: 'app-training-detail-page',
  standalone: true,
  imports: [
    DecimalPipe,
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
      lucideCrown,
      lucideFileText,
      lucideFlag,
      lucideFlame,
      lucideHeadphones,
      lucideImage,
      lucideLayoutDashboard,
      lucideLock,
      lucideMedal,
      lucidePlay,
      lucideShield,
      lucideStar,
      lucideTarget,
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
  `,
  template: `
    <div class="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
      <!-- Gamification Status Bar -->
      <div class="mb-4 flex items-center justify-between">
        <a hlmBtn variant="ghost" size="sm" class="-ml-2" [routerLink]="backLink()">
          <ng-icon name="lucideArrowLeft" />
          Back to project
        </a>

        <nav class="flex items-center gap-1" aria-label="Your learning stats">
          <div
            class="group relative flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-semibold transition-colors hover:bg-primary/5 hover:border-primary/30 cursor-default"
            role="status"
            [attr.aria-label]="'Level ' + gamification.level()"
          >
            <div
              class="flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold"
              style="background: var(--brand-gradient); color: white;"
            >
              {{ gamification.level() }}
            </div>
            <span class="hidden text-muted-foreground sm:inline">Level</span>
            <span
              class="pointer-events-none absolute -bottom-9 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2.5 py-1 text-xs font-medium text-background opacity-0 shadow-lg transition-opacity group-hover:opacity-100"
              >Your current level</span
            >
          </div>

          <div
            class="group relative flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-semibold transition-colors hover:bg-amber-50 hover:border-amber-300 dark:hover:bg-amber-950/20 dark:hover:border-amber-700 cursor-default"
            role="status"
            [attr.aria-label]="gamification.totalXp() + ' experience points'"
          >
            <ng-icon name="lucideZap" class="text-amber-500" />
            <span class="tabular-nums">{{ gamification.totalXp() | number }}</span>
            <span
              class="pointer-events-none absolute -bottom-9 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2.5 py-1 text-xs font-medium text-background opacity-0 shadow-lg transition-opacity group-hover:opacity-100"
              >Total XP earned</span
            >
          </div>

          <div
            class="group relative flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-semibold transition-colors hover:bg-orange-50 hover:border-orange-300 dark:hover:bg-orange-950/20 dark:hover:border-orange-700 cursor-default"
            role="status"
            [attr.aria-label]="gamification.streakDays() + ' day streak'"
          >
            <ng-icon name="lucideFlame" class="text-orange-500" />
            <span class="tabular-nums">{{ gamification.streakDays() }}</span>
            <span
              class="pointer-events-none absolute -bottom-9 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2.5 py-1 text-xs font-medium text-background opacity-0 shadow-lg transition-opacity group-hover:opacity-100"
              >Day streak</span
            >
          </div>

          @if (quizAccuracy() > 0) {
            <div
              class="group relative hidden items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-semibold transition-colors hover:bg-green-50 hover:border-green-300 dark:hover:bg-green-950/20 dark:hover:border-green-700 cursor-default sm:flex"
              role="status"
              [attr.aria-label]="quizAccuracy() + ' percent quiz accuracy'"
            >
              <ng-icon name="lucideTarget" class="text-green-500" />
              <span class="tabular-nums">{{ quizAccuracy() }}%</span>
              <span
                class="pointer-events-none absolute -bottom-9 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2.5 py-1 text-xs font-medium text-background opacity-0 shadow-lg transition-opacity group-hover:opacity-100"
                >Quiz accuracy</span
              >
            </div>
          }
        </nav>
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

      @if (training(); as t) {
        <!-- Two-column layout -->
        <div class="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
          <!-- ============ LEFT COLUMN: Learning Path ============ -->
          <div class="space-y-6">
            <!-- Progress Hero -->
            <section
              hlmCard
              class="overflow-hidden border-0 bg-gradient-to-br from-primary/5 via-background to-primary/10 shadow-lg"
            >
              <div hlmCardContent class="p-6 sm:p-8">
                <div class="flex flex-col items-center gap-6 sm:flex-row sm:items-start">
                  <div class="relative flex shrink-0 items-center justify-center">
                    <svg width="110" height="110" viewBox="0 0 120 120" class="drop-shadow-lg">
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
                      <span class="text-2xl font-bold tracking-tight"
                        >{{ overallProgress() }}%</span
                      >
                      <span
                        class="text-[0.6rem] font-semibold uppercase tracking-widest text-muted-foreground"
                      >
                        complete
                      </span>
                    </div>
                  </div>

                  <div class="flex-1 space-y-3 text-center sm:text-left">
                    <div>
                      <h1 class="text-xl font-bold tracking-tight sm:text-2xl">{{ t.title }}</h1>
                      @if (t.description) {
                        <p class="mt-1 text-sm text-muted-foreground">{{ t.description }}</p>
                      }
                    </div>
                    <div class="flex flex-wrap justify-center gap-4 sm:justify-start">
                      <div class="flex items-center gap-1.5 text-sm">
                        <ng-icon name="lucideFlag" class="text-primary" />
                        <span class="font-semibold"
                          >{{ completedModuleCount() }}/{{ modules().length }}</span
                        >
                        <span class="text-muted-foreground">modules</span>
                      </div>
                      <div class="flex items-center gap-1.5 text-sm">
                        <ng-icon name="lucideUsers" class="text-blue-500" />
                        <span class="font-semibold">{{ allAssignments().length }}</span>
                        <span class="text-muted-foreground">learners</span>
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
                        <div
                          class="flex items-center justify-between text-xs text-muted-foreground"
                        >
                          <span
                            >{{ completedModuleCount() }} of {{ modules().length }} modules
                            completed</span
                          >
                        </div>
                        <div class="h-2 w-full overflow-hidden rounded-full bg-muted/60">
                          <div
                            class="h-full rounded-full bg-gradient-to-r from-primary to-primary/80 transition-all duration-700"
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
                    <span hlmBadge variant="outline" class="text-xs">
                      {{ activeModule()!.moduleType | titlecase }}
                    </span>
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
                        @if (activeContent()!.videoUrl) {
                          <video
                            controls
                            preload="metadata"
                            class="aspect-video w-full rounded-xl bg-black"
                            [src]="activeContent()!.videoUrl!"
                          >
                            Your browser does not support video playback.
                          </video>
                        } @else {
                          <div
                            class="flex aspect-video items-center justify-center rounded-xl border border-dashed bg-muted/30"
                          >
                            <div class="space-y-2 text-center">
                              <ng-icon name="lucidePlay" class="text-3xl text-muted-foreground" />
                              <p class="text-sm text-muted-foreground">
                                Video is still being generated.
                              </p>
                            </div>
                          </div>
                        }
                      }
                      @default {
                        <p class="py-4 text-center text-sm text-muted-foreground">
                          Content viewer for "{{ activeContent()!.type }}" modules is not
                          implemented yet.
                        </p>
                      }
                    }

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
                          Complete Module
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
            <section class="px-2">
              <h2 class="mb-6 text-center text-lg font-semibold tracking-tight">Learning Path</h2>
              @if (modulesLoading()) {
                <div class="flex flex-col items-center gap-4">
                  @for (_ of skeletonRows; track $index) {
                    <hlm-skeleton class="h-16 w-16 rounded-full" />
                    <hlm-skeleton class="h-8 w-1 rounded" />
                  }
                </div>
              } @else if (moduleNodes().length === 0) {
                <p class="py-8 text-center text-sm text-muted-foreground">
                  No modules configured yet.
                </p>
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
                            <ng-icon name="lucideCheck" class="text-green-600" />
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
                        <p class="mt-2 text-center text-sm font-bold text-primary">
                          Training Complete!
                        </p>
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
          </div>

          <!-- ============ RIGHT COLUMN: Leaderboard + Stats ============ -->
          <aside class="space-y-5">
            <!-- Training Leaderboard -->
            <section hlmCard class="overflow-hidden">
              <div hlmCardHeader class="pb-3">
                <div class="flex items-center gap-2">
                  <ng-icon name="lucideTrophy" class="text-amber-500" />
                  <h2 hlmCardTitle class="text-base">Leaderboard</h2>
                </div>
                <p class="text-xs text-muted-foreground">Ranked by training progress</p>
              </div>
              <div hlmCardContent class="px-4 pb-4">
                @if (assignmentsLoading()) {
                  <div class="space-y-3">
                    @for (_ of skeletonRows; track $index) {
                      <hlm-skeleton class="h-12 w-full rounded-lg" />
                    }
                  </div>
                } @else if (rankedLearners().length === 0) {
                  <p class="py-6 text-center text-sm text-muted-foreground">
                    No learners assigned yet.
                  </p>
                } @else {
                  <div class="space-y-1.5">
                    @for (learner of rankedLearners(); track learner.rank) {
                      <div
                        class="flex items-center gap-3 rounded-lg px-3 py-2.5 transition-colors"
                        [class.bg-primary/5]="learner.isViewer"
                        [class.border]="learner.isViewer"
                        [class.border-primary/20]="learner.isViewer"
                      >
                        <!-- Rank -->
                        <div class="flex h-7 w-7 shrink-0 items-center justify-center">
                          @if (learner.rank <= 3) {
                            <ng-icon
                              [name]="rankIcon(learner.rank)"
                              [class]="rankIconClass(learner.rank)"
                            />
                          } @else {
                            <span class="text-xs font-bold text-muted-foreground">{{
                              learner.rank
                            }}</span>
                          }
                        </div>

                        <!-- Avatar -->
                        @if (learner.avatarUrl) {
                          <img
                            [src]="learner.avatarUrl"
                            [alt]="learner.displayName"
                            class="h-8 w-8 rounded-full object-cover"
                          />
                        } @else {
                          <div
                            class="flex h-8 w-8 items-center justify-center rounded-full bg-muted text-xs font-bold uppercase"
                          >
                            {{ learner.displayName.charAt(0) }}
                          </div>
                        }

                        <!-- Name + progress bar -->
                        <div class="flex-1 min-w-0">
                          <p class="text-sm font-medium truncate">
                            {{ learner.displayName }}
                            @if (learner.isViewer) {
                              <span class="text-xs text-muted-foreground">(you)</span>
                            }
                          </p>
                          <div class="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-muted/60">
                            <div
                              class="h-full rounded-full transition-all duration-500"
                              [class.bg-amber-400]="learner.rank === 1"
                              [class.bg-slate-400]="learner.rank === 2"
                              [class.bg-amber-600]="learner.rank === 3"
                              [class.bg-primary/60]="learner.rank > 3"
                              [style.width.%]="learner.progressPct"
                            ></div>
                          </div>
                        </div>

                        <!-- Score -->
                        <div class="shrink-0 text-right">
                          <span class="text-sm font-bold tabular-nums"
                            >{{ learner.progressPct }}%</span
                          >
                          @if (learner.status === 'completed') {
                            <p class="text-[0.6rem] font-semibold text-green-600">Done</p>
                          }
                        </div>
                      </div>
                    }
                  </div>
                }
              </div>
            </section>
          </aside>
        </div>
      }
    </div>
  `,
})
export class TrainingDetailPage implements OnInit, OnDestroy {
  private readonly route = inject(ActivatedRoute);
  private readonly orgFacade = inject(OrganizationFacade);
  private readonly trainingFacade = inject(TrainingFacade);
  private readonly trainingService = inject(TrainingService);
  private readonly api = inject(ApiClient);
  protected readonly gamification = inject(GamificationFacade);
  private readonly sessionService = inject(LearningSessionService);
  private readonly mediaTracker = inject(MediaTracker);

  private activeSessionId: string | null = null;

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
  protected readonly allAssignments = computed<readonly TrainingAssignment[]>(() => {
    return this.overview()?.assignments ?? [];
  });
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

  // Gamification computed
  protected readonly quizAccuracy = computed(
    () => this.gamification.profile()?.quizAccuracyPct ?? 0,
  );

  protected readonly levelProgressPct = computed(() => {
    const p = this.gamification.profile();
    if (!p) return 0;
    const currentLevelXp = (p.level - 1) ** 2 * 100;
    const nextLevelXp = p.level ** 2 * 100;
    const range = nextLevelXp - currentLevelXp;
    if (range <= 0) return 100;
    return Math.min(100, Math.round(((p.totalXp - currentLevelXp) / range) * 100));
  });

  // Leaderboard: all assigned users ranked by progress desc
  protected readonly rankedLearners = computed<readonly RankedLearner[]>(() => {
    const overview = this.overview();
    if (!overview) return [];

    const entries = overview.leaderboard.slice().sort((a, b) => {
      if (b.progressPct !== a.progressPct) return b.progressPct - a.progressPct;
      return 0;
    });

    const viewerId = overview.viewerAssignment?.userId;
    return entries.map((entry, i) => ({
      rank: i + 1,
      displayName: entry.displayName || entry.userId.substring(0, 8),
      avatarUrl: entry.avatarUrl,
      progressPct: entry.progressPct,
      status: entry.status,
      isViewer: entry.userId === viewerId,
    }));
  });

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
    const assignment = this.viewerAssignment();
    if (assignment) return assignment.progressPct;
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
    if (!trainingId) return;
    await Promise.all([
      this.trainingFacade.ensureTrainingOverview(trainingId),
      this.gamification.loadProfile(),
    ]);
  }

  ngOnDestroy(): void {
    this.mediaTracker.detach();
    void this.endLearningSession();
  }

  protected moduleIcon(type: string): string {
    return MODULE_ICON[type] ?? 'lucideFileText';
  }

  protected rankIcon(rank: number): string {
    return RANK_ICON[rank] ?? 'lucideStar';
  }

  protected rankIconClass(rank: number): string {
    switch (rank) {
      case 1:
        return 'text-amber-400 text-lg';
      case 2:
        return 'text-slate-400 text-lg';
      case 3:
        return 'text-amber-600 text-lg';
      default:
        return 'text-muted-foreground';
    }
  }

  protected isActiveNode(node: ModuleNode): boolean {
    return this.activeModule()?.id === node.module.id;
  }

  protected async openModule(node: ModuleNode): Promise<void> {
    if (node.status === 'locked') return;

    const mod = node.module;
    this.mediaTracker.detach();
    this.activeModule.set(mod);
    this.activeContent.set(null);
    this.contentLoading.set(true);

    const projectId = this.training()?.projectId;
    if (!projectId) {
      this.contentLoading.set(false);
      return;
    }

    await this.startLearningSession();

    const content = await this.fetchModuleContent(mod.moduleType, projectId);
    this.contentLoading.set(false);
    this.activeContent.set(content);

    if (mod.moduleType === 'audio' && this.activeSessionId) {
      this.attachAudioTracker(mod.id);
    }
    if (mod.moduleType === 'video' && this.activeSessionId) {
      this.attachVideoTracker(mod.id);
    }

    setTimeout(() => {
      document
        .querySelector('app-training-detail-page section[hlmCard].border-primary\\/30')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 50);
  }

  protected async closeModule(): Promise<void> {
    this.mediaTracker.detach();
    await this.endLearningSession();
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
      this.mediaTracker.detach();
      await this.endLearningSession();
      await Promise.all([
        this.trainingFacade.ensureTrainingOverview(this.trainingId(), { force: true }),
        this.gamification.loadProfile(),
      ]);
      this.activeModule.set(null);
      this.activeContent.set(null);
    }
  }

  private async startLearningSession(): Promise<void> {
    if (this.activeSessionId) {
      return;
    }
    const trainingId = this.trainingId();
    if (!trainingId) return;
    const result = await this.sessionService.startSession(trainingId);
    this.activeSessionId = result.data?.id ?? null;
  }

  private async endLearningSession(): Promise<void> {
    if (!this.activeSessionId) return;
    await this.sessionService.endSession(this.activeSessionId);
    this.activeSessionId = null;
  }

  private attachAudioTracker(moduleId: string): void {
    if (!this.activeSessionId) return;
    this.mediaTracker.attach({
      sessionId: this.activeSessionId,
      stepId: moduleId,
      mediaType: 'audio',
    });

    setTimeout(() => {
      const audio = document.querySelector<HTMLAudioElement>('app-training-detail-page audio');
      if (!audio) return;
      audio.addEventListener('play', () => this.mediaTracker.onPlay(audio.currentTime));
      audio.addEventListener('pause', () => this.mediaTracker.onPause(audio.currentTime));
      audio.addEventListener('seeked', () =>
        this.mediaTracker.onSeek(audio.currentTime, audio.currentTime),
      );
      audio.addEventListener('ended', () => this.mediaTracker.onPlaybackEnd(audio.duration));
      audio.addEventListener('timeupdate', () =>
        this.mediaTracker.updatePosition(audio.currentTime),
      );
    }, 100);
  }

  private attachVideoTracker(moduleId: string): void {
    if (!this.activeSessionId) return;
    this.mediaTracker.attach({
      sessionId: this.activeSessionId,
      stepId: moduleId,
      mediaType: 'video',
    });

    setTimeout(() => {
      const video = document.querySelector<HTMLVideoElement>('app-training-detail-page video');
      if (!video) return;
      video.addEventListener('play', () => this.mediaTracker.onPlay(video.currentTime));
      video.addEventListener('pause', () => this.mediaTracker.onPause(video.currentTime));
      video.addEventListener('seeked', () =>
        this.mediaTracker.onSeek(video.currentTime, video.currentTime),
      );
      video.addEventListener('ended', () => this.mediaTracker.onPlaybackEnd(video.duration));
      video.addEventListener('timeupdate', () =>
        this.mediaTracker.updatePosition(video.currentTime),
      );
    }, 100);
  }

  private async fetchModuleContent(type: string, projectId: string): Promise<ModuleContent | null> {
    switch (type) {
      case 'summary': {
        const r = await this.api.get<{ content: string | null }>(
          `/api/v1/summarization/${projectId}`,
        );
        return r.data
          ? {
              type,
              text: r.data.content,
              imageUrl: null,
              audioUrl: null,
              audioFormat: null,
              videoUrl: null,
            }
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
              videoUrl: null,
            }
          : null;
      }
      case 'mindmap': {
        const r = await this.api.get<{ mermaid: string | null }>(`/api/v1/mindmap/${projectId}`);
        return r.data
          ? {
              type,
              text: r.data.mermaid,
              imageUrl: null,
              audioUrl: null,
              audioFormat: null,
              videoUrl: null,
            }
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
              videoUrl: null,
            }
          : null;
      }
      case 'video': {
        const r = await this.api.get<{
          video_url: string | null;
        }>(`/api/v1/video/${projectId}`);
        return r.data
          ? {
              type,
              text: null,
              imageUrl: null,
              audioUrl: null,
              audioFormat: null,
              videoUrl: r.data.video_url,
            }
          : null;
      }
      default:
        return {
          type,
          text: null,
          imageUrl: null,
          audioUrl: null,
          audioFormat: null,
          videoUrl: null,
        };
    }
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
