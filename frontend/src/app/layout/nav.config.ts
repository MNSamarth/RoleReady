export interface NavItem {
  readonly title: string;
  readonly url: string;
  readonly icon: string;
}

export function buildNavItems(orgSlug: string): readonly NavItem[] {
  return [
    { title: 'Dashboard', url: `/${orgSlug}/dashboard`, icon: 'lucideLayoutDashboard' },
    { title: 'Training', url: `/${orgSlug}/training`, icon: 'lucidePlay' },
    { title: 'League', url: `/${orgSlug}/league`, icon: 'lucideTrophy' },
    { title: 'Projects', url: `/${orgSlug}/projects`, icon: 'lucideFolder' },
  ];
}

export function buildAdminNavItem(orgSlug: string): NavItem {
  return { title: 'Settings', url: `/${orgSlug}/settings`, icon: 'lucideSettings' };
}
