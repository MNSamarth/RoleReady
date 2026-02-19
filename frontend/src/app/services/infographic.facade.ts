import { inject, Injectable, signal } from '@angular/core';
import { InfographicService } from './infographic.service';
import type { Infographic } from '../domain/infographic.types';
import { infraError, type InfographicError } from '../domain/infographic.errors';

@Injectable()
export class InfographicFacade {
  private readonly infographicService = inject(InfographicService);

  readonly infographic = signal<Infographic | null>(null);
  readonly isLoading = signal(false);
  readonly isGenerating = signal(false);

  async loadInfographic(projectId: string): Promise<InfographicError | null> {
    this.isLoading.set(true);
    const { data, errorMessage } = await this.infographicService.getInfographic(projectId);
    this.isLoading.set(false);

    if (errorMessage) {
      // 404 is expected when no infographic has been generated yet
      if (errorMessage.includes('not found') || errorMessage.includes('404')) {
        return null;
      }
      return infraError(errorMessage);
    }

    this.infographic.set(data);
    return null;
  }

  async generateInfographic(projectId: string): Promise<InfographicError | null> {
    this.isGenerating.set(true);
    const { data, errorMessage } = await this.infographicService.generateInfographic(projectId);
    this.isGenerating.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }

    this.infographic.set(data);
    return null;
  }
}
