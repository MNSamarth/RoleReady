import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnDestroy,
  OnInit,
  signal,
} from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgIcon, provideIcons } from '@ng-icons/core';
import {
  lucideArrowLeft,
  lucideBadgeCheck,
  lucideCircleAlert,
  lucideExternalLink,
  lucideSettings,
  lucideX,
} from '@ng-icons/lucide';
import { HlmAlertImports } from '@app/ui/alert';
import { HlmBadgeImports } from '@app/ui/badge';
import { HlmButtonImports } from '@app/ui/button';
import { HlmCardImports } from '@app/ui/card';
import { HlmDialogImports } from '@app/ui/dialog';
import { HlmIconImports } from '@app/ui/icon';
import { HlmItemImports } from '@app/ui/item';
import { HlmSkeletonImports } from '@app/ui/skeleton';
import { HlmSpinnerImports } from '@app/ui/spinner';
import { ProjectFacade } from '../../services/project.facade';
import { OrganizationFacade } from '../../services/organization.facade';
import { InfographicFacade } from '../../services/infographic.facade';

@Component({
  selector: 'app-project-detail-page',
  imports: [
    RouterLink,
    NgIcon,
    HlmAlertImports,
    HlmBadgeImports,
    HlmButtonImports,
    HlmCardImports,
    HlmDialogImports,
    HlmIconImports,
    HlmItemImports,
    HlmSkeletonImports,
    HlmSpinnerImports,
  ],
  providers: [
    provideIcons({
      lucideArrowLeft,
      lucideBadgeCheck,
      lucideCircleAlert,
      lucideExternalLink,
      lucideSettings,
      lucideX,
    }),
    InfographicFacade,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-4xl space-y-8">
      <header class="mb-3">
        <div class="mb-4 flex items-center justify-between -ml-2">
          <a hlmBtn variant="ghost" size="sm" [routerLink]="projectsLink()">
            <ng-icon name="lucideArrowLeft" />
            Back to projects
          </a>
          @if (isAdmin() && project()) {
            <a hlmBtn variant="outline" size="sm" [routerLink]="['settings']">
              <ng-icon name="lucideSettings" />
              Settings
            </a>
          }
        </div>
        @if (project(); as proj) {
          <div class="space-y-2">
            <div class="flex items-center gap-3">
              <h1 class="text-2xl font-bold tracking-tight">{{ proj.projectName }}</h1>
              <span
                class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium"
                [class]="statusClass(proj.status)"
              >
                {{ statusLabel(proj.status) }}
              </span>
            </div>
              @if (hasIntegrations()) {
              <div class="flex flex-wrap items-center gap-1.5">
                @if (proj.githubLink) {
                  <a
                    hlmBadge
                    [href]="proj.githubLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900"
                  >
                    <ng-icon name="lucideBadgeCheck" />
                    GitHub
                  </a>
                }
                @if (proj.jiraLink) {
                  <a
                    hlmBadge
                    [href]="proj.jiraLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900"
                  >
                    <ng-icon name="lucideBadgeCheck" />
                    Jira
                  </a>
                }
                @if (proj.confluenceLink) {
                  <a
                    hlmBadge
                    [href]="proj.confluenceLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900"
                  >
                    <ng-icon name="lucideBadgeCheck" />
                    Confluence
                  </a>
                }
              </div>
            }

            @if (proj.projectDescription) {
              <p class="text-sm text-muted-foreground">{{ proj.projectDescription }}</p>
            }
            <time class="block text-xs text-muted-foreground" [attr.datetime]="proj.createdAt">
              Created {{ formatDate(proj.createdAt) }}
            </time>
          </div>
        }
      </header>

      <hr />

      <!-- Pipeline Progress Bar -->
      @if (project(); as proj) {
        @if (isPipelineRunning(proj.status)) {
          <section hlmCard>
            <div hlmCardContent class="py-4">
              <div class="flex items-center gap-3">
                <hlm-spinner class="text-sm" />
                <div class="flex-1">
                  <p class="text-sm font-medium">{{ pipelineMessage(proj.status) }}</p>
                  <div class="mt-2 h-2 w-full rounded-full bg-muted">
                    <div
                      class="h-2 rounded-full bg-primary transition-all duration-500"
                      [style.width]="pipelineProgress(proj.status) + '%'"
                    ></div>
                  </div>
                </div>
              </div>
            </div>
          </section>
        }
        @if (proj.status === 'failed') {
          <div hlmAlert variant="destructive">
            <ng-icon hlm hlmAlertIcon name="lucideCircleAlert" />
            <p hlmAlertDescription>
              The pipeline failed for this project. Please check the backend logs or try again.
            </p>
          </div>
        }
      }

      @if (isLoading()) {
        <!-- Skeleton: header -->
        <div class="space-y-2" role="status" aria-label="Loading project">
          <hlm-skeleton class="h-8 w-64" />
          <hlm-skeleton class="h-4 w-96" />
          <div class="flex gap-1.5 pt-1">
            <hlm-skeleton class="h-5 w-20 rounded-full" />
            <hlm-skeleton class="h-5 w-16 rounded-full" />
          </div>
        </div>
        <!-- Skeleton: details card -->
        <section hlmCard>
          <div hlmCardHeader>
            <hlm-skeleton class="h-5 w-20" />
          </div>
          <div hlmCardContent class="space-y-3">
            <div class="flex gap-2">
              <hlm-skeleton class="h-4 w-24" />
              <hlm-skeleton class="h-4 w-32" />
            </div>
            <div class="flex gap-2">
              <hlm-skeleton class="h-4 w-24" />
              <hlm-skeleton class="h-4 w-32" />
            </div>
          </div>
        </section>
      } @else if (!project()) {
        <div hlmAlert variant="destructive">
          <ng-icon hlm hlmAlertIcon name="lucideCircleAlert" />
          <p hlmAlertDescription>Project not found.</p>
        </div>
      } @else {
        <!-- Infographic -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Infographic</h2>
                <p hlmCardDescription>AI-generated visual summary of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            @if (infographicFacade.isLoading()) {
              <div class="flex gap-4">
                <div class="w-56 shrink-0 space-y-2">
                  <hlm-skeleton class="aspect-square w-full rounded-sm" />
                  <hlm-skeleton class="h-4 w-24" />
                  <hlm-skeleton class="h-3 w-full" />
                </div>
              </div>
            } @else if (infographicFacade.isGenerating()) {
              <div class="flex items-center gap-2 text-sm text-muted-foreground py-4">
                <hlm-spinner class="text-sm" />
                Generating infographic... This may take a moment.
              </div>
            } @else if (infographicFacade.infographic(); as info) {
              <div class="flex flex-wrap gap-4">
                @if (info.imageUrl) {
                  <hlm-dialog>
                    <button
                      hlmDialogTrigger
                      hlmItem
                      variant="outline"
                      class="w-56 shrink-0 cursor-pointer hover:bg-accent/50"
                    >
                      <div hlmItemHeader>
                        <img
                          [src]="info.imageUrl"
                          alt="Project infographic"
                          class="aspect-square w-full rounded-sm object-cover"
                        />
                      </div>
                      <div hlmItemContent>
                        <div hlmItemTitle>{{ formatDate(info.createdAt) }}</div>
                        <p hlmItemDescription>TODO: description</p>
                      </div>
                    </button>
                    <ng-template hlmDialogPortal>
                      <div hlmDialogContent class="sm:max-w-2xl p-2">
                        <button
                          hlmBtn
                          variant="ghost"
                          size="icon-sm"
                          class="absolute end-2 top-2 z-10"
                          hlmDialogClose
                        >
                          <span class="sr-only">Close</span>
                          <ng-icon name="lucideX" />
                        </button>
                        <img
                          [src]="info.imageUrl"
                          alt="Project infographic"
                          class="w-full rounded-md"
                        />
                      </div>
                    </ng-template>
                  </hlm-dialog>
                }
              </div>
              @if (info.infographicText) {
                <details class="mt-4">
                  <summary class="cursor-pointer text-sm font-medium">Text outline</summary>
                  <div class="prose prose-sm max-w-none dark:prose-invert mt-2">
                    <p class="whitespace-pre-line">{{ info.infographicText }}</p>
                  </div>
                </details>
              }
            } @else {
              <div class="space-y-3 py-2">
                <p class="text-sm text-muted-foreground">
                  No infographic has been generated for this project yet.
                </p>
              </div>
            }

            @if (infographicError()) {
              <div hlmAlert variant="destructive" class="mt-4">
                <ng-icon hlm hlmAlertIcon name="lucideCircleAlert" />
                <p hlmAlertDescription>{{ infographicError() }}</p>
              </div>
            }
          </div>
        </section>

        <!-- Audio -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Audio</h2>
                <p hlmCardDescription>AI-generated audio overview of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            <div class="space-y-3 py-2">
              <p class="text-sm text-muted-foreground">
                TODO: No audio has been generated for this project yet.
              </p>
            </div>
          </div>
        </section>

        <!-- Slide -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Slide</h2>
                <p hlmCardDescription>AI-generated slide overview of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            <div class="space-y-3 py-2">
              <p class="text-sm text-muted-foreground">
                TODO: No slide has been generated for this project yet.
              </p>

            </div>
          </div>
        </section>

        <!-- Wiki -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Slide</h2>
                <p hlmCardDescription>AI-generated slide overview of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            <div class="space-y-3 py-2">
              <p class="text-sm text-muted-foreground">
                TODO: No slide has been generated for this project yet.
              </p>

            </div>
          </div>
        </section>
      }
    </div>
  `,
})
export class ProjectDetailPage implements OnInit, OnDestroy {
  private readonly projectFacade = inject(ProjectFacade);
  private readonly orgFacade = inject(OrganizationFacade);
  protected readonly infographicFacade = inject(InfographicFacade);
  private readonly route = inject(ActivatedRoute);

  private pollTimer: ReturnType<typeof setInterval> | null = null;

  protected readonly isLoading = signal(true);
  protected readonly isAdmin = computed(() => this.orgFacade.isAdmin());
  protected readonly projectsLink = computed(() => `/${this.orgFacade.activeOrgSlug()}/projects`);
  protected readonly infographicError = signal<string | null>(null);

  protected readonly project = computed(() => {
    const projectId = this.route.snapshot.paramMap.get('projectId');
    return this.projectFacade.projects().find((p) => p.id === projectId) ?? null;
  });

  protected readonly hasIntegrations = computed(() => {
    const proj = this.project();
    if (!proj) return false;
    return !!(proj.githubLink || proj.jiraLink || proj.confluenceLink);
  });

  async ngOnInit(): Promise<void> {
    const error = await this.projectFacade.loadProjects();
    this.isLoading.set(false);

    if (error) {
      console.error('[ProjectDetailPage] loadProjects failed:', error);
      return;
    }

    const proj = this.project();
    if (proj) {
      // Load infographic if the project has completed the pipeline
      if (proj.status === 'completed') {
        const loadError = await this.infographicFacade.loadInfographic(proj.id);
        if (loadError) {
          this.infographicError.set(loadError.message);
        }
      }

      // Start polling if the pipeline is still running
      if (this.isPipelineRunning(proj.status)) {
        this.startPolling(proj.id);
      }
    }
  }

  ngOnDestroy(): void {
    this.stopPolling();
  }

  // ── Polling ──────────────────────────────────────────────────────────

  private startPolling(projectId: string): void {
    this.pollTimer = setInterval(async () => {
      await this.projectFacade.refreshProject(projectId);
      const proj = this.project();
      if (proj && !this.isPipelineRunning(proj.status)) {
        this.stopPolling();
        // Load generated content once pipeline finishes
        if (proj.status === 'completed') {
          const loadError = await this.infographicFacade.loadInfographic(proj.id);
          if (loadError) {
            this.infographicError.set(loadError.message);
          }
        }
      }
    }, 5000);
  }

  private stopPolling(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  // ── Status helpers ───────────────────────────────────────────────────

  protected isPipelineRunning(status: string): boolean {
    return ['created', 'ingesting', 'ingestion_completed', 'generating_assets'].includes(status);
  }

  protected pipelineMessage(status: string): string {
    const msgs: Record<string, string> = {
      created: 'Pipeline is starting\u2026',
      ingesting: 'Ingesting project data\u2026',
      ingestion_completed: 'Data ingestion complete. Starting AI generation\u2026',
      generating_assets: 'Generating AI content (infographic, mindmap, audio)\u2026',
    };
    return msgs[status] ?? 'Processing\u2026';
  }

  protected pipelineProgress(status: string): number {
    const pct: Record<string, number> = {
      created: 10,
      ingesting: 35,
      ingestion_completed: 55,
      generating_assets: 80,
    };
    return pct[status] ?? 0;
  }

  protected statusLabel(status: string): string {
    const labels: Record<string, string> = {
      created: 'Created',
      ingesting: 'Ingesting\u2026',
      ingestion_completed: 'Ingested',
      generating_assets: 'Generating\u2026',
      completed: 'Completed',
      failed: 'Failed',
    };
    return labels[status] ?? status;
  }

  protected statusClass(status: string): string {
    const classes: Record<string, string> = {
      created: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
      ingesting: 'bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300',
      ingestion_completed: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900 dark:text-indigo-300',
      generating_assets: 'bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300',
      completed: 'bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300',
      failed: 'bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300',
    };
    return classes[status] ?? 'bg-gray-100 text-gray-700';
  }

  protected formatDate(iso: string): string {
    return new Date(iso).toLocaleDateString();
  }
}
