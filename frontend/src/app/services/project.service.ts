import { Injectable } from '@angular/core';
import { getSupabaseClientState } from '../lib/supabase.client';
import type { Project, CreateProjectPayload, UpdateProjectPayload } from '../domain/project.types';
import type { ServiceResult } from '../domain/service-result';

interface ProjectRow {
  id: string;
  project_name: string;
  project_description: string | null;
  github_link: string | null;
  jira_link: string | null;
  confluence_link: string | null;
  organization_id: string;
  created_at: string;
  updated_at: string;
}

function toProject(row: ProjectRow): Project {
  return {
    id: row.id,
    projectName: row.project_name,
    projectDescription: row.project_description,
    githubLink: row.github_link,
    jiraLink: row.jira_link,
    confluenceLink: row.confluence_link,
    organizationId: row.organization_id,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

@Injectable({ providedIn: 'root' })
export class ProjectService {
  private readonly clientState = getSupabaseClientState();

  async getProjectsByOrganization(orgId: string): Promise<ServiceResult<Project[]>> {
    if (!this.clientState.client) {
      return { data: null, errorMessage: this.clientState.error };
    }

    const { data, error } = await this.clientState.client
      .schema('RoleReady')
      .from('project')
      .select(
        'id, project_name, project_description, github_link, jira_link, confluence_link, organization_id, created_at, updated_at',
      )
      .eq('organization_id', orgId)
      .order('created_at', { ascending: false });

    if (error) {
      return { data: null, errorMessage: error.message };
    }

    const projects = (data as ProjectRow[]).map(toProject);
    return { data: projects, errorMessage: null };
  }

  async createProject(payload: CreateProjectPayload): Promise<ServiceResult<Project>> {
    if (!this.clientState.client) {
      return { data: null, errorMessage: this.clientState.error };
    }

    const { data, error } = await this.clientState.client
      .schema('RoleReady')
      .from('project')
      .insert({
        project_name: payload.projectName,
        project_description: payload.projectDescription,
        organization_id: payload.organizationId,
      })
      .select(
        'id, project_name, project_description, github_link, jira_link, confluence_link, organization_id, created_at, updated_at',
      )
      .single();

    if (error) {
      return { data: null, errorMessage: error.message };
    }

    return { data: toProject(data as ProjectRow), errorMessage: null };
  }

  async updateProject(
    projectId: string,
    payload: UpdateProjectPayload,
  ): Promise<ServiceResult<Project>> {
    if (!this.clientState.client) {
      return { data: null, errorMessage: this.clientState.error };
    }

    const { data, error } = await this.clientState.client
      .schema('RoleReady')
      .from('project')
      .update({
        project_name: payload.projectName,
        project_description: payload.projectDescription,
        github_link: payload.githubLink,
        jira_link: payload.jiraLink,
        confluence_link: payload.confluenceLink,
      })
      .eq('id', projectId)
      .select(
        'id, project_name, project_description, github_link, jira_link, confluence_link, organization_id, created_at, updated_at',
      )
      .single();

    if (error) {
      return { data: null, errorMessage: error.message };
    }

    return { data: toProject(data as ProjectRow), errorMessage: null };
  }
}
