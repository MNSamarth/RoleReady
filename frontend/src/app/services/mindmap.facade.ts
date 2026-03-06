import { inject, Injectable, signal } from '@angular/core';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { MindmapService } from './mindmap.service';
import { GenerationJobFacadeBase } from './generation-job.facade-base';
import type { Mindmap } from '../domain/mindmap.types';
import { infraError, type MindmapError } from '../domain/mindmap.errors';
import { MermaidRendererService } from './mermaid-renderer.service';

@Injectable()
export class MindmapFacade extends GenerationJobFacadeBase {
  private readonly mindmapService = inject(MindmapService);
  private readonly mermaidRenderer = inject(MermaidRendererService);
  private readonly sanitizer = inject(DomSanitizer);

  readonly mindmap = signal<Mindmap | null>(null);
  readonly svg = signal<SafeHtml | null>(null);
  readonly isLoading = signal(false);

  async loadMindmap(projectId: string): Promise<MindmapError | null> {
    this.isLoading.set(true);
    const { data, errorMessage } = await this.mindmapService.getMindmap(projectId);
    this.isLoading.set(false);

    if (errorMessage) {
      if (errorMessage.includes('not found') || errorMessage.includes('404')) {
        this.mindmap.set(null);
        this.svg.set(null);
        return null;
      }
      return infraError(errorMessage);
    }

    if (!data) {
      this.mindmap.set(null);
      this.svg.set(null);
      return null;
    }

    this.mindmap.set(data);
    const renderError = await this.renderMermaid(projectId, data.mermaid);
    if (renderError) {
      return renderError;
    }

    return null;
  }

  async generateMindmap(projectId: string, query: string): Promise<MindmapError | null> {
    this.generationStatus.set('pending');
    this.generationError.set(null);
    const { data, errorMessage } = await this.mindmapService.generateMindmap(projectId, query);

    if (errorMessage) {
      this.generationStatus.set('failed');
      this.generationError.set(errorMessage);
      return infraError(errorMessage);
    }

    if (data?.mindmap) {
      this.mindmap.set(data.mindmap);
      const renderError = await this.renderMermaid(projectId, data.mindmap.mermaid);
      this.generationStatus.set('idle');
      if (renderError) {
        return renderError;
      }
      return null;
    }

    if (data?.jobId) {
      this.subscribeToGenerationJob(
        projectId,
        'mindmap_generation',
        async (activeProjectId) => this.loadMindmap(activeProjectId),
        'Mindmap generation failed.',
      );
      return null;
    }

    this.generationStatus.set('idle');
    return null;
  }

  async checkForActiveJob(projectId: string, retries = 3): Promise<void> {
    await this.checkForActiveGenerationJob(
      projectId,
      'mindmap_generation',
      async (activeProjectId) => this.loadMindmap(activeProjectId),
      'Mindmap generation failed.',
      retries,
    );
  }

  dismissError(): void {
    this.generationStatus.set('idle');
    this.generationError.set(null);
  }

  private async renderMermaid(projectId: string, code: string): Promise<MindmapError | null> {
    try {
      const svg = await this.mermaidRenderer.render(code, `mindmap-${projectId}`);
      this.svg.set(this.sanitizer.bypassSecurityTrustHtml(svg));
      return null;
    } catch (error) {
      this.svg.set(null);
      if (error instanceof Error) {
        return infraError(`Failed to render mindmap: ${error.message}`);
      }
      return infraError('Failed to render mindmap');
    }
  }
}
