import { ComponentFixture, TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';

import { Dashboard } from './dashboard';
import { DashboardFacade } from '../services/dashboard.facade';
import { OrganizationFacade } from '../services/organization.facade';

describe('Dashboard', () => {
  let component: Dashboard;
  let fixture: ComponentFixture<Dashboard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Dashboard],
      providers: [
        {
          provide: DashboardFacade,
          useValue: {
            managerSummaryCards: signal([]),
            managerTrainings: signal([]),
            internInProgressTrainings: signal([]),
            internCompletedTrainings: signal([]),
            overallProgress: signal(0),
            isLoading: signal(false),
            errorMessage: signal(null),
          },
        },
        {
          provide: OrganizationFacade,
          useValue: {
            isAdmin: signal(false),
          },
        },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(Dashboard);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
