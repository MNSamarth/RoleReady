// Runtime config is injected via <script src="assets/app-config.js"> in index.html.
// See public/assets/app-config.example.js for the template.
const config = (window as unknown as { __APP_CONFIG__?: Record<string, string> }).__APP_CONFIG__ || {};

export const environment = {
  supabaseUrl: config['SUPABASE_URL'] || '',
  supabaseKey: config['SUPABASE_KEY'] || '',
  apiBaseUrl: config['API_BASE_URL'] || 'http://localhost:8000',
};
