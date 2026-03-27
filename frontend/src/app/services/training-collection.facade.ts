import { effect, inject, Injectable, signal } from '@angular/core';
import type { Training } from '../domain/training.types';
import { OrganizationFacade } from './organization.facade';
import { TrainingService } from './training.service';

@Injectable({ providedIn: 'root' })
export class TrainingCollectionFacade {
  private readonly orgFacade = inject(OrganizationFacade);
  private readonly trainingService = inject(TrainingService);

  readonly trainings = signal<Training[]>([]);
  readonly isLoading = signal(false);
  readonly errorMessage = signal<string | null>(null);

  private requestSequence = 0;

  constructor() {
    effect(() => {
      const orgId = this.orgFacade.activeOrgId();
      void this.refresh(orgId);
    });
  }

  private async refresh(orgId: string | null): Promise<void> {
    const requestId = ++this.requestSequence;

    if (!orgId) {
      this.clearState();
      return;
    }

    this.isLoading.set(true);
    this.errorMessage.set(null);

    const { data, errorMessage } = await this.trainingService.getTrainingsByOrganization(orgId);

    if (requestId !== this.requestSequence) {
      return;
    }

    this.isLoading.set(false);

    if (errorMessage) {
      this.trainings.set([]);
      this.errorMessage.set(errorMessage);
      return;
    }

    this.trainings.set(data ?? []);
  }

  private clearState(): void {
    this.trainings.set([]);
    this.isLoading.set(false);
    this.errorMessage.set(null);
  }
}
