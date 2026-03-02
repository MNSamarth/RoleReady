import { inject, Injectable, signal } from '@angular/core';
import mermaid from 'mermaid';
import { MindmapService } from './mindmap.service';
import type { Mindmap } from '../domain/mindmap.types';
import { infraError, type MindmapError } from '../domain/mindmap.errors';

@Injectable()
export class MindmapFacade {
  private readonly mindmapService = inject(MindmapService);

  private mermaidInitialized = false;

  readonly mindmap = signal<Mindmap | null>(null);
  readonly svg = signal<string | null>(null);
  readonly isLoading = signal(false);
  readonly isGenerating = signal(false);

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
    this.isGenerating.set(true);
    const { data, errorMessage } = await this.mindmapService.generateMindmap(projectId, query);
    this.isGenerating.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }
    if (!data) {
      return infraError('Mindmap generation returned no data');
    }

    this.mindmap.set(data);
    const renderError = await this.renderMermaid(projectId, data.mermaid);
    if (renderError) {
      return renderError;
    }
    return null;
  }

  private async renderMermaid(projectId: string, code: string): Promise<MindmapError | null> {
    try {
      if (!this.mermaidInitialized) {
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          theme: 'default',
        });
        this.mermaidInitialized = true;
      }

      const id = `mindmap-${projectId}-${Date.now()}`;
      const { svg } = await mermaid.render(id, code);
      this.svg.set(svg);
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
