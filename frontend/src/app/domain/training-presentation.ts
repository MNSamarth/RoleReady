import type { ProjectStatus } from './project.types';

export type TrainingAccentTone = 'ocean' | 'sky' | 'indigo' | 'cyan';

export interface TrainingCoverAsset {
  readonly url: string;
  readonly alt: string;
}

const TRAINING_COVER_IMAGES: readonly TrainingCoverAsset[] = [
  {
    url: 'https://images.unsplash.com/photo-1515879218367-8466d910aaa4?q=80&w=1200&auto=format&fit=crop',
    alt: 'Laptop and notebook on a team workspace table',
  },
  {
    url: 'https://images.unsplash.com/photo-1501785888041-af3ef285b470?q=80&w=1200&auto=format&fit=crop',
    alt: 'Person standing on a ridge during sunrise',
  },
  {
    url: 'https://images.unsplash.com/photo-1496307042754-b4aa456c4a2d?q=80&w=1200&auto=format&fit=crop',
    alt: 'City skyline with glass office buildings',
  },
  {
    url: 'https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?q=80&w=1200&auto=format&fit=crop',
    alt: 'Sunrise silhouette behind a ridge line',
  },
] as const;

export function getTrainingCoverAsset(trainingId: string): TrainingCoverAsset {
  return TRAINING_COVER_IMAGES[hashText(trainingId) % TRAINING_COVER_IMAGES.length];
}

export function trainingStatusToLabel(status: ProjectStatus): string {
  switch (status) {
    case 'created':
      return 'Waiting for sources';
    case 'ingesting':
      return 'Ingesting';
    case 'ingestion_completed':
      return 'Ready for generation';
    case 'generating_assets':
      return 'Generating assets';
    case 'completed':
      return 'Completed';
    case 'failed':
      return 'Needs attention';
  }
}

export function trainingStatusToProgress(status: ProjectStatus): number {
  switch (status) {
    case 'created':
      return 12;
    case 'ingesting':
      return 35;
    case 'ingestion_completed':
      return 58;
    case 'generating_assets':
      return 82;
    case 'completed':
      return 100;
    case 'failed':
      return 18;
  }
}

export function trainingStatusToAccent(status: ProjectStatus): TrainingAccentTone {
  switch (status) {
    case 'completed':
      return 'ocean';
    case 'ingesting':
    case 'ingestion_completed':
      return 'sky';
    case 'generating_assets':
      return 'cyan';
    case 'created':
    case 'failed':
      return 'indigo';
  }
}

export function formatConnectedSourceLabel(sourceCount: number): string {
  if (sourceCount <= 0) return 'No sources connected';
  return sourceCount === 1 ? '1 source connected' : `${sourceCount} sources connected`;
}

export function formatSourceCountLabel(sourceCount: number): string {
  if (sourceCount <= 0) return 'No sources';
  return sourceCount === 1 ? '1 source' : `${sourceCount} sources`;
}

function hashText(value: string): number {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0;
  }
  return hash;
}
