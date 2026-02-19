import { inject, Injectable } from '@angular/core';
import { ApiClient } from './api.client';
import type { Infographic } from '../domain/infographic.types';
import type { ServiceResult } from '../domain/service-result';

interface InfographicRow {
  id: string;
  project_id: string;
  image_url: string | null;
  is_processed: boolean;
  infographic_text?: string | null;
  created_at: string;
  updated_at: string;
}

function toInfographic(row: InfographicRow): Infographic {
  return {
    id: row.id,
    projectId: row.project_id,
    imageUrl: row.image_url,
    isProcessed: row.is_processed,
    infographicText: row.infographic_text ?? null,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

@Injectable({ providedIn: 'root' })
export class InfographicService {
  private readonly api = inject(ApiClient);

  async getInfographic(projectId: string): Promise<ServiceResult<Infographic>> {
    const result = await this.api.get<InfographicRow>(`/api/v1/infographics/${projectId}`);

    if (result.errorMessage) {
      return { data: null, errorMessage: result.errorMessage };
    }

    return { data: toInfographic(result.data!), errorMessage: null };
  }

  async generateInfographic(projectId: string): Promise<ServiceResult<Infographic>> {
    const result = await this.api.post<InfographicRow>('/api/v1/infographics/generate', {
      project_id: projectId,
    });

    if (result.errorMessage) {
      return { data: null, errorMessage: result.errorMessage };
    }

    return { data: toInfographic(result.data!), errorMessage: null };
  }
}
