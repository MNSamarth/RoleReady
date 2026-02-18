import { Routes } from '@angular/router';
import { Dashboard } from './dashboard/dashboard';
import { authGuard } from './guards/auth.guard';
import { guestGuard } from './guards/guest.guard';
import { LandingPage } from './landing-page/landing-page';
import { MainLayoutComponent } from './layout/main-layout';
import { LoginPage } from './login-page/login-page';
import { VideoPlayer } from './video-player/video-player';

export const routes: Routes = [
  { path: '', pathMatch: 'full', component: LandingPage },
  { path: 'login', canActivate: [guestGuard], component: LoginPage },
  {
    path: '',
    component: MainLayoutComponent,
    canActivate: [authGuard],
    children: [
      { path: 'dashboard', component: Dashboard },
      { path: 'train', component: VideoPlayer },
    ],
  },
];
