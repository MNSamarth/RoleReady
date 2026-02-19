import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { NgIcon, provideIcons } from '@ng-icons/core';
import { lucideCircleAlert, lucideLoader, lucidePencil, lucidePlus } from '@ng-icons/lucide';
import { HlmAlertImports } from '@app/ui/alert';
import { HlmButtonImports } from '@app/ui/button';
import { HlmCardImports } from '@app/ui/card';
import { HlmFormFieldImports } from '@app/ui/form-field';
import { HlmIconImports } from '@app/ui/icon';
import { HlmInputImports } from '@app/ui/input';
import { HlmLabelImports } from '@app/ui/label';
import { HlmSkeletonImports } from '@app/ui/skeleton';
import { HlmSpinnerImports } from '@app/ui/spinner';
import { HlmTableImports } from '@app/ui/table';
import { ProjectFacade } from '../../services/project.facade';
import { OrganizationFacade } from '../../services/organization.facade';

@Component({
  selector: 'app-projects-page',
  imports: [
    FormsModule,
    RouterLink,
    NgIcon,
    HlmAlertImports,
    HlmButtonImports,
    HlmCardImports,
    HlmFormFieldImports,
    HlmIconImports,
    HlmInputImports,
    HlmLabelImports,
    HlmSkeletonImports,
    HlmSpinnerImports,
    HlmTableImports,
  ],
  providers: [provideIcons({ lucideCircleAlert, lucideLoader, lucidePencil, lucidePlus })],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-4xl space-y-8">
      <header>
        <h1 class="text-2xl font-bold tracking-tight">Projects</h1>
        <p class="text-sm text-muted-foreground">Manage projects for your organization.</p>
      </header>

      @if (isAdmin()) {
        <!-- Create Form -->
        <section hlmCard>
          <div hlmCardHeader>
            <h2 hlmCardTitle>Create a new project</h2>
          </div>
          <div hlmCardContent>
            @if (createError()) {
              <div hlmAlert variant="destructive" class="mb-4">
                <ng-icon hlm hlmAlertIcon name="lucideCircleAlert" />
                <p hlmAlertDescription>{{ createError() }}</p>
              </div>
            }
            <form #createForm="ngForm" class="flex items-end gap-3" (ngSubmit)="onCreate()">
              <hlm-form-field class="flex-1">
                <label hlmLabel for="project-name">Project name</label>
                <input
                  hlmInput
                  id="project-name"
                  type="text"
                  placeholder="My Project"
                  required
                  minlength="1"
                  [(ngModel)]="projectName"
                  name="projectName"
                  class="w-full"
                />
                <hlm-error>Project name is required</hlm-error>
                <hlm-hint>&nbsp;</hlm-hint>
              </hlm-form-field>
              <hlm-form-field class="flex-1">
                <label hlmLabel for="project-description">Description</label>
                <input
                  hlmInput
                  id="project-description"
                  type="text"
                  placeholder="Brief description"
                  required
                  minlength="1"
                  [(ngModel)]="projectDescription"
                  name="projectDescription"
                  class="w-full"
                />
                <hlm-error>Description is required</hlm-error>
                <hlm-hint>&nbsp;</hlm-hint>
              </hlm-form-field>
              <div class="pb-7">
                <button
                  hlmBtn
                  type="submit"
                  [disabled]="createForm.invalid || projectFacade.isSaving()"
                >
                  @if (projectFacade.isSaving()) {
                    <hlm-spinner class="text-sm" />
                    Creating...
                  } @else {
                    <ng-icon name="lucidePlus" />
                    Create
                  }
                </button>
              </div>
            </form>
          </div>
        </section>
      }

      <!-- Projects Table -->
      <section hlmCard>
        <div hlmCardHeader>
          <h2 hlmCardTitle>Projects</h2>
          <p hlmCardDescription>All projects in this organization.</p>
        </div>
        <div hlmCardContent>
          @if (projectFacade.isLoading()) {
            <div class="space-y-4" role="status" aria-label="Loading projects">
              @for (_ of skeletonRows; track $index) {
                <div class="flex items-center gap-4">
                  <hlm-skeleton class="h-4 w-40" />
                  <hlm-skeleton class="h-4 w-56" />
                  <hlm-skeleton class="h-4 w-24" />
                </div>
              }
            </div>
          } @else if (projectFacade.projects().length === 0) {
            <p class="py-4 text-sm text-muted-foreground">
              No projects yet. Create one above to get started.
            </p>
          } @else {
            <div hlmTableContainer>
              <table hlmTable>
                <thead hlmTHead>
                  <tr hlmTr>
                    <th hlmTh>Name</th>
                    <th hlmTh>Description</th>
                    <th hlmTh>Created</th>
                    @if (isAdmin()) {
                      <th hlmTh class="w-16"><span class="sr-only">Actions</span></th>
                    }
                  </tr>
                </thead>
                <tbody hlmTBody>
                  @for (project of projectFacade.projects(); track project.id) {
                    <tr hlmTr class="cursor-pointer" [routerLink]="[project.id]">
                      <td hlmTd class="font-medium">{{ project.projectName }}</td>
                      <td hlmTd class="text-muted-foreground">
                        {{ project.projectDescription || '—' }}
                      </td>
                      <td hlmTd class="text-muted-foreground">
                        {{ formatDate(project.createdAt) }}
                      </td>
                      @if (isAdmin()) {
                        <td hlmTd>
                          <a
                            hlmBtn
                            variant="ghost"
                            size="icon-sm"
                            [routerLink]="[project.id, 'settings']"
                            [attr.aria-label]="'Edit ' + project.projectName"
                          >
                            <ng-icon name="lucidePencil" />
                          </a>
                        </td>
                      }
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </div>
      </section>
    </div>
  `,
})
export class ProjectsPage implements OnInit {
  protected readonly projectFacade = inject(ProjectFacade);
  private readonly orgFacade = inject(OrganizationFacade);

  protected readonly isAdmin = computed(() => this.orgFacade.isAdmin());

  protected readonly skeletonRows = Array.from({ length: 3 });

  protected projectName = '';
  protected projectDescription = '';
  protected readonly createError = signal<string | null>(null);

  async ngOnInit(): Promise<void> {
    const error = await this.projectFacade.loadProjects();
    if (error) {
      console.error('[ProjectsPage] loadProjects failed:', error);
    }
  }

  protected async onCreate(): Promise<void> {
    this.createError.set(null);

    const orgId = this.orgFacade.activeOrgId();
    if (!orgId) return;

    const error = await this.projectFacade.createProject({
      projectName: this.projectName.trim(),
      projectDescription: this.projectDescription.trim(),
      organizationId: orgId,
    });

    if (error) {
      this.createError.set(error.message);
      return;
    }

    this.projectName = '';
    this.projectDescription = '';
  }

  protected formatDate(iso: string): string {
    return new Date(iso).toLocaleDateString();
  }
}
