import { inject, Injectable, OnDestroy, signal } from '@angular/core';
import { IngestionService } from './ingestion.service';
import type { Job } from '../domain/ingestion.types';
import { infraError, type IngestionError } from '../domain/ingestion.errors';

const POLL_INTERVAL_MS = 3_000;

@Injectable()
export class IngestionFacade implements OnDestroy {
  private readonly ingestionService = inject(IngestionService);

  readonly latestGithubJob = signal<Job | null>(null);
  readonly isStarting = signal(false);

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private activeProjectId: string | null = null;

  async checkForActiveJob(projectId: string): Promise<void> {
    this.activeProjectId = projectId;

    const { data } = await this.ingestionService.getProjectJobs(projectId, 'github_ingestion');
    if (!data || data.length === 0) return;

    const latest = data[0];
    this.latestGithubJob.set(latest);

    if (latest.status === 'pending' || latest.status === 'running') {
      this.startPolling(projectId);
    }
  }

  async startGithubIngestion(projectId: string, repoUrl: string): Promise<IngestionError | null> {
    this.isStarting.set(true);
    this.activeProjectId = projectId;

    const { data, errorMessage } = await this.ingestionService.startGithubIngestion(
      projectId,
      repoUrl,
    );
    this.isStarting.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }

    // Optimistically set a pending job
    this.latestGithubJob.set({
      id: data!.jobId,
      projectId,
      userId: '',
      jobType: 'github_ingestion',
      status: 'pending',
      errorMessage: null,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    });

    this.startPolling(projectId);
    return null;
  }

  ngOnDestroy(): void {
    this.stopPolling();
  }

  private startPolling(projectId: string): void {
    this.stopPolling();

    this.pollTimer = setInterval(async () => {
      const { data } = await this.ingestionService.getProjectJobs(projectId, 'github_ingestion');
      if (!data || data.length === 0) return;

      const latest = data[0];
      this.latestGithubJob.set(latest);

      if (latest.status === 'completed' || latest.status === 'failed') {
        this.stopPolling();
      }
    }, POLL_INTERVAL_MS);
  }

  private stopPolling(): void {
    if (this.pollTimer !== null) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }
}
