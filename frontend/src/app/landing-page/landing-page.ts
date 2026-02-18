import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { HlmButtonImports } from '@app/ui/button';

@Component({
  selector: 'app-landing-page',
  imports: [RouterLink, HlmButtonImports],
  template: `
    <main class="landing-bg flex min-h-svh flex-col text-white">
      <!-- Nav -->
      <nav class="flex items-center justify-between px-6 py-5 sm:px-10">
        <span class="text-lg font-bold tracking-tight">RoleReady</span>
        <a hlmBtn routerLink="/login" variant="ghost-inverse" class="rounded-full px-5">
          Sign in
        </a>
      </nav>

      <!-- Hero -->
      <section class="flex flex-1 flex-col items-center justify-center px-6 text-center">
        <p
          class="mb-4 inline-block rounded-full bg-white/10 px-4 py-1.5 text-xs font-medium tracking-wide text-white/80 ring-1 ring-white/20"
        >
          AI-Powered Onboarding Platform
        </p>
        <h1
          class="max-w-3xl text-4xl font-bold leading-tight tracking-tight sm:text-5xl md:text-6xl"
        >
          Turn company knowledge into
          <span class="text-cyan-300">interactive onboarding</span>
        </h1>
        <p class="mt-5 max-w-xl text-base leading-relaxed text-white/70 sm:text-lg">
          RoleReady transforms GitHub, Jira, and internal docs into AI-generated videos, text, and
          role-specific learning paths. New hires ramp up 2-3x faster.
        </p>
        <div class="mt-8 flex gap-4">
          <a hlmBtn routerLink="/login" variant="inverse" size="lg" class="rounded-full">
            Get Started
          </a>
        </div>
      </section>
    </main>
  `,
  styles: `
    .landing-bg {
      background-color: #005eff;
      background-image:
        radial-gradient(circle farthest-corner at top left, #54d1ff 0%, rgba(225, 243, 97, 0) 50%),
        radial-gradient(circle farthest-side at top right, #251d91 0%, rgba(181, 176, 177, 0) 10%),
        radial-gradient(
          circle farthest-corner at bottom right,
          #54d1ff 0%,
          rgba(204, 104, 119, 0) 33%
        ),
        radial-gradient(
          circle farthest-corner at top right,
          #0c056775 0%,
          rgba(155, 221, 240, 0) 50%
        ),
        radial-gradient(ellipse at bottom center, #54d1ff 0%, rgba(254, 43, 0, 0) 80%);
    }
  `,
})
export class LandingPage {}
