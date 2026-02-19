export interface Project {
  readonly id: string;
  readonly projectName: string;
  readonly projectDescription: string | null;
  readonly githubLink: string | null;
  readonly jiraLink: string | null;
  readonly confluenceLink: string | null;
  readonly organizationId: string;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface CreateProjectPayload {
  readonly projectName: string;
  readonly projectDescription: string;
  readonly organizationId: string;
}

export interface UpdateProjectPayload {
  readonly projectName: string;
  readonly projectDescription: string;
  readonly githubLink: string | null;
  readonly jiraLink: string | null;
  readonly confluenceLink: string | null;
}
