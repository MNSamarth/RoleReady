#!/bin/sh
set -e

CONFIG_PATH="/usr/share/nginx/html/assets/app-config.js"

# Generate runtime config from environment variables.
# Falls back to empty strings so the app can show a "not configured" message.
cat > "$CONFIG_PATH" <<EOF
window.__APP_CONFIG__ = {
  SUPABASE_URL: '${SUPABASE_URL:-}',
  SUPABASE_KEY: '${SUPABASE_KEY:-}',
  API_BASE_URL: '${API_BASE_URL:-}',
};
EOF

echo "[entrypoint] Wrote runtime config to $CONFIG_PATH"

# Hand off to nginx
exec nginx -g 'daemon off;'
