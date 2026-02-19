import { inject, Injectable, signal } from '@angular/core';
import { ProjectService } from './project.service';
import { OrganizationFacade } from './organization.facade';
import type { Project, CreateProjectPayload, UpdateProjectPayload } from '../domain/project.types';
import { infraError, type ProjectError } from '../domain/project.errors';

@Injectable({ providedIn: 'root' })
export class ProjectFacade {
  private readonly projectService = inject(ProjectService);
  private readonly orgFacade = inject(OrganizationFacade);

  readonly projects = signal<Project[]>([]);
  readonly isLoading = signal(false);
  readonly isSaving = signal(false);

  async loadProjects(): Promise<ProjectError | null> {
    const orgId = this.orgFacade.activeOrgId();
    if (!orgId) return infraError('No active organization');

    this.isLoading.set(true);
    const { data, errorMessage } = await this.projectService.getProjectsByOrganization(orgId);
    this.isLoading.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }

    this.projects.set(data ?? []);
    return null;
  }

  async createProject(payload: CreateProjectPayload): Promise<ProjectError | null> {
    this.isSaving.set(true);
    const { data, errorMessage } = await this.projectService.createProject(payload);
    this.isSaving.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }

    if (data) {
      this.projects.update((list) => [data, ...list]);
    }

    return null;
  }

  async updateProject(
    projectId: string,
    payload: UpdateProjectPayload,
  ): Promise<ProjectError | null> {
    this.isSaving.set(true);
    const { data, errorMessage } = await this.projectService.updateProject(projectId, payload);
    this.isSaving.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }

    if (data) {
      this.projects.update((list) => list.map((p) => (p.id === projectId ? data : p)));
    }

    return null;
  }
}
