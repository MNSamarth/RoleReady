export type JobType = 'github_ingestion' | 'document_ingestion' | 'infographic_generation';
export type JobStatus = 'pending' | 'running' | 'completed' | 'failed';

export interface Job {
  readonly id: string;
  readonly projectId: string;
  readonly userId: string;
  readonly jobType: JobType;
  readonly status: JobStatus;
  readonly errorMessage: string | null;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface StartIngestionResponse {
  readonly message: string;
  readonly projectId: string;
  readonly jobId: string;
}
