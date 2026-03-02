import { inject, Injectable, signal } from '@angular/core';
import { AudioService } from './audio.service';
import type { Audio } from '../domain/audio.types';
import { infraError, type AudioError } from '../domain/audio.errors';

@Injectable()
export class AudioFacade {
  private readonly audioService = inject(AudioService);

  readonly audio = signal<Audio | null>(null);
  readonly isLoading = signal(false);
  readonly isGenerating = signal(false);

  async loadAudio(projectId: string): Promise<AudioError | null> {
    this.isLoading.set(true);
    const { data, errorMessage } = await this.audioService.getAudio(projectId);
    this.isLoading.set(false);

    if (errorMessage) {
      if (errorMessage.includes('not found') || errorMessage.includes('404')) {
        this.audio.set(null);
        return null;
      }
      return infraError(errorMessage);
    }

    this.audio.set(data);
    return null;
  }

  async generateAudio(projectId: string): Promise<AudioError | null> {
    this.isGenerating.set(true);
    const { data, errorMessage } = await this.audioService.generateAudio(projectId);
    this.isGenerating.set(false);

    if (errorMessage) {
      return infraError(errorMessage);
    }

    this.audio.set(data);
    return null;
  }
}
