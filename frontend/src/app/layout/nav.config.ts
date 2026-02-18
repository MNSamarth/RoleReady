export interface NavItem {
  readonly title: string;
  readonly url: string;
  readonly icon: string;
}

export const NAV_ITEMS: readonly NavItem[] = [
  { title: 'Dashboard', url: '/dashboard', icon: 'lucideLayoutDashboard' },
  { title: 'Training', url: '/train', icon: 'lucidePlay' },
];
