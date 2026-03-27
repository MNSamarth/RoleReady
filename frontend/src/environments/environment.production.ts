// Runtime config is injected via <script src="assets/app-config.js"> in index.html.
// In Docker, docker-entrypoint.sh generates this file from environment variables.
const config = (window as unknown as { __APP_CONFIG__?: Record<string, string> }).__APP_CONFIG__ || {};

export const environment = {
  supabaseUrl: config['SUPABASE_URL'] || '',
  supabaseKey: config['SUPABASE_KEY'] || '',
  apiBaseUrl: config['API_BASE_URL'] || '',
};
