import {
  isViewerAssignedToTraining,
  resolveViewerTrainingProgress,
  toTrainingCardViewModel,
} from './training-presentation';
import type { TrainingSummary } from './training.types';

function buildTrainingSummary(overrides: Partial<TrainingSummary> = {}): TrainingSummary {
  return {
    id: 'training-1',
    projectId: 'project-1',
    title: 'Architecture Basics',
    description: 'Foundational architecture training.',
    status: 'published',
    createdBy: 'user-1',
    createdAt: '2026-04-07T00:00:00.000Z',
    updatedAt: '2026-04-07T00:00:00.000Z',
    moduleCount: 4,
    assignmentCount: 3,
    averageProgressPct: 84,
    viewerAssignmentId: 'assignment-1',
    viewerAssignmentStatus: 'in_progress',
    viewerProgressPct: 50,
    ...overrides,
  };
}

describe('training presentation progress', () => {
  it('uses viewer progress for admin cards instead of team averages', () => {
    const viewModel = toTrainingCardViewModel(buildTrainingSummary(), 'admin');

    expect(viewModel.progress).toBe(50);
  });

  it('falls back to zero when the viewer is not assigned', () => {
    const progress = resolveViewerTrainingProgress(
      buildTrainingSummary({
        viewerAssignmentId: null,
        viewerAssignmentStatus: null,
        viewerProgressPct: null,
      }),
    );

    expect(progress).toBe(0);
  });

  it('detects whether the viewer is assigned to the training', () => {
    expect(isViewerAssignedToTraining(buildTrainingSummary())).toBe(true);
    expect(
      isViewerAssignedToTraining(
        buildTrainingSummary({
          viewerAssignmentId: null,
        }),
      ),
    ).toBe(false);
  });
});
