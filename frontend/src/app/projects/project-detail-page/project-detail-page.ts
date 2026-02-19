import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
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
} from '@ng-icons/lucide';
import { HlmAlertImports } from '@app/ui/alert';
import { HlmBadgeImports } from '@app/ui/badge';
import { HlmButtonImports } from '@app/ui/button';
import { HlmCardImports } from '@app/ui/card';
import { HlmIconImports } from '@app/ui/icon';
import { HlmSkeletonImports } from '@app/ui/skeleton';
import { HlmSpinnerImports } from '@app/ui/spinner';
import { ProjectFacade } from '../../services/project.facade';
import { OrganizationFacade } from '../../services/organization.facade';

@Component({
  selector: 'app-project-detail-page',
  imports: [
    RouterLink,
    NgIcon,
    HlmAlertImports,
    HlmBadgeImports,
    HlmButtonImports,
    HlmCardImports,
    HlmIconImports,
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
    }),
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-4xl space-y-8">
      <header>
        <a hlmBtn variant="ghost" size="sm" [routerLink]="projectsLink()" class="mb-4 -ml-2">
          <ng-icon name="lucideArrowLeft" />
          Back to projects
        </a>
        @if (project(); as proj) {
          <div class="flex items-start justify-between">
            <div class="space-y-2">
              <h1 class="text-2xl font-bold tracking-tight">{{ proj.projectName }}</h1>
              @if (proj.projectDescription) {
                <p class="text-sm text-muted-foreground">{{ proj.projectDescription }}</p>
              }
              @if (hasIntegrations()) {
                <div class="flex flex-wrap gap-1.5 pt-1">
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
            </div>
            @if (isAdmin()) {
              <a hlmBtn variant="outline" size="sm" [routerLink]="['settings']">
                <ng-icon name="lucideSettings" />
                Settings
              </a>
            }
          </div>
        }
      </header>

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
        <!-- Details -->
        <section hlmCard>
          <div hlmCardHeader>
            <h2 hlmCardTitle>Details</h2>
          </div>
          <div hlmCardContent>
            <dl class="space-y-3 text-sm">
              <div class="flex gap-2">
                <dt class="font-medium w-24">Created</dt>
                <dd class="text-muted-foreground">{{ formatDate(project()!.createdAt) }}</dd>
              </div>
              <div class="flex gap-2">
                <dt class="font-medium w-24">Updated</dt>
                <dd class="text-muted-foreground">{{ formatDate(project()!.updatedAt) }}</dd>
              </div>
            </dl>
          </div>
        </section>
      }
    </div>
  `,
})
export class ProjectDetailPage implements OnInit {
  private readonly projectFacade = inject(ProjectFacade);
  private readonly orgFacade = inject(OrganizationFacade);
  private readonly route = inject(ActivatedRoute);

  protected readonly isLoading = signal(true);
  protected readonly isAdmin = computed(() => this.orgFacade.isAdmin());
  protected readonly projectsLink = computed(() => `/${this.orgFacade.activeOrgSlug()}/projects`);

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
    }
  }

  protected formatDate(iso: string): string {
    return new Date(iso).toLocaleDateString();
  }
}
