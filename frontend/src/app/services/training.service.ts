import { inject, Injectable } from '@angular/core';
import type { ServiceResult } from '../domain/service-result';
import type { Training, TrainingSource } from '../domain/training.types';
import { ProjectService } from './project.service';

@Injectable({ providedIn: 'root' })
export class TrainingService {
  private readonly projectService = inject(ProjectService);

  async getTrainingsByOrganization(orgId: string): Promise<ServiceResult<Training[]>> {
    const result = await this.projectService.getProjectsByOrganization(orgId);

    if (result.errorMessage) {
      return { data: null, errorMessage: result.errorMessage };
    }

    return {
      data: (result.data ?? []).map((project) => ({
        sources: toTrainingSources(project),
        id: project.id,
        title: project.projectName,
        description: project.projectDescription,
        organizationId: project.organizationId,
        status: project.status,
        createdAt: project.createdAt,
        updatedAt: project.updatedAt,
      })),
      errorMessage: null,
    };
  }
}

function toTrainingSources(project: {
  readonly githubLink: string | null;
  readonly jiraLink: string | null;
  readonly confluenceLink: string | null;
}): readonly TrainingSource[] {
  const sources: TrainingSource[] = [];

  if (isConfiguredLink(project.githubLink)) {
    sources.push({
      kind: 'github',
      label: 'GitHub',
      url: project.githubLink,
    });
  }

  if (isConfiguredLink(project.jiraLink)) {
    sources.push({
      kind: 'jira',
      label: 'Jira',
      url: project.jiraLink,
    });
  }

  if (isConfiguredLink(project.confluenceLink)) {
    sources.push({
      kind: 'confluence',
      label: 'Confluence',
      url: project.confluenceLink,
    });
  }

  return sources;
}

function isConfiguredLink(value: string | null): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}
