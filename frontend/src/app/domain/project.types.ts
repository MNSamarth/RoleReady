export type ProjectStatus =
  | 'created'
  | 'ingesting'
  | 'ingestion_completed'
  | 'generating_assets'
  | 'completed'
  | 'failed';

export interface Project {
  readonly id: string;
  readonly projectName: string;
  readonly projectDescription: string | null;
  readonly githubLink: string | null;
  readonly jiraLink: string | null;
  readonly confluenceLink: string | null;
  readonly organizationId: string;
  readonly status: ProjectStatus;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface CreateProjectPayload {
  readonly projectName: string;
  readonly projectDescription: string;
  readonly organizationId: string;
  readonly githubLink?: string | null;
  readonly jiraLink?: string | null;
  readonly confluenceLink?: string | null;
}

export interface UpdateProjectPayload {
  readonly projectName: string;
  readonly projectDescription: string;
  readonly githubLink: string | null;
  readonly jiraLink: string | null;
  readonly confluenceLink: string | null;
}
