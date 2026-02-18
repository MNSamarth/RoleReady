export interface OrgConfig {
  readonly name: string;
  readonly logoUrl: string | null;
}

export const ORG_CONFIG: OrgConfig = {
  name: 'USC Inc',
  logoUrl: '/uscinc-logo.webp',
};
