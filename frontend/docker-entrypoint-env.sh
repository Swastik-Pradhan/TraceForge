#!/bin/sh
set -eu

if [ -n "${VITE_API_BASE_URL:-}" ]; then
  ESCAPED=$(printf '%s' "$VITE_API_BASE_URL" | sed 's/\\/\\\\/g; s/"/\\"/g')
  cat > /usr/share/nginx/html/env-config.js <<EOF
window.__TRACEFORGE_CONFIG__ = { API_BASE_URL: "${ESCAPED}" };
EOF
fi
