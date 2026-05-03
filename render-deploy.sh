#!/usr/bin/env bash
# Deploy the full Connection Maker stack to Render via render.yaml

set -e

# Check render CLI
if ! command -v render &> /dev/null; then
  echo "render CLI not found. Install it:"
  echo "  macOS:   brew install render"
  echo "  Linux:   curl -fsSL https://render.com/install-cli.sh | sh"
  echo "  Windows: https://render.com/docs/cli"
  exit 1
fi

echo "Deploying Connection Maker to Render..."
render blueprint sync --yes

echo ""
echo "Deployment initiated. Check service status:"
echo "  API:      https://connection-maker-api.onrender.com/api/health"
echo "  Web:      https://connection-maker-web.onrender.com"
echo "  Ollama:   https://connection-maker-ollama.onrender.com/api/tags"
echo ""
echo "IMPORTANT — Set these secrets manually in the Render dashboard:"
echo "  OPENAI_API_KEY       (connection-maker-api)"
echo "  RESEND_API_KEY       (connection-maker-api, optional)"
echo "  NEWSLETTER_RECIPIENTS (connection-maker-api, optional)"
echo ""
echo "After Ollama service is running, pull the model:"
echo "  render ssh connection-maker-ollama"
echo "  ollama pull llama3.1:8b"
echo ""
echo "Then run smoke tests against production:"
echo "  OLLAMA_BASE_URL=https://connection-maker-ollama.onrender.com \\"
echo "  DATABASE_URL=<render-postgres-url> \\"
echo "  python scripts/check_parity.py"
