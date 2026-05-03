# Connection Maker - Render Deployment Guide

This guide walks you through deploying the Neurotech Hub Connection Maker platform to [Render](https://render.com) using the included `render.yaml` Blueprint.

## Prerequisites

1. Your code must be pushed to a GitHub or GitLab repository connected to your Render account.
2. You will need external API keys:
   - **OpenAI API Key** (`OPENAI_API_KEY`) for high-quality LLM tasks.
   - **Resend API Key** (`RESEND_API_KEY`) for sending the newsletter.
3. Render account with billing enabled (required for the GPU-backed Ollama service and the paid API Starter plan).

## Deployment Steps

### 1. Deploy via Blueprint

The project is fully configured as Infrastructure as Code via `render.yaml`.

1. Log in to the [Render Dashboard](https://dashboard.render.com).
2. Click **New +** and select **Blueprint**.
3. Connect your GitHub/GitLab repository.
4. Render will automatically detect the `render.yaml` file and propose creating four services:
   - **connection-maker-db**: A PostgreSQL Database (Free plan).
   - **connection-maker-api**: A FastAPI Backend (Starter plan - to avoid cold starts for cron jobs).
   - **connection-maker-web**: A Next.js Dashboard (Free plan).
   - **connection-maker-ollama**: A GPU-enabled Docker service running Ollama.
5. Click **Apply** to start the deployment.

### 2. Configure Environment Variables

The Blueprint sets up most environment variables automatically (like linking the database and frontend URL). However, you must manually set your secrets.

1. Go to the **connection-maker-api** service in the Render dashboard.
2. Navigate to the **Environment** tab.
3. Add or update the following Environment Variables:
   - `OPENAI_API_KEY`: Your OpenAI API key (starts with `sk-...`).
   - `RESEND_API_KEY`: Your Resend API key.
   - `NEWSLETTER_RECIPIENTS`: Comma-separated email addresses to receive the newsletter.
4. Check the `OLLAMA_BASE_URL` variable. The `render.yaml` defaults to `https://connection-maker-ollama.onrender.com`. If Render assigns a different URL to your Ollama service, update this variable to match.

### 3. Initialize the Ollama Model

The `connection-maker-ollama` service boots up the raw Ollama server, but it does not come with the `llama3.1:8b` model pre-downloaded. It stores data on a persistent disk, so you only need to do this once.

1. Wait for the **connection-maker-ollama** service to deploy successfully.
2. In the Render Dashboard, go to the **connection-maker-ollama** service.
3. Click on the **Shell** tab to open a terminal into the container.
4. Run the following command to download the model:
   ```bash
   ollama pull llama3.1:8b
   ```
5. Wait for the download to complete (it will be saved to the attached persistent disk).

### 4. Verify the Deployment

1. The database tables will be created automatically when the FastAPI application starts up.
2. Open the URL of the **connection-maker-web** service to verify the Next.js frontend is running.
3. Open the URL of the **connection-maker-api** service appended with `/docs` (e.g., `https://connection-maker-api.onrender.com/docs`) to verify the backend is running and the Swagger UI is accessible.

## Architecture & Cost Notes

- **Database**: Runs on the Free PostgreSQL tier (expires after 30 days of inactivity on Free, consider upgrading if it goes to production).
- **Web Frontend**: Runs on the Free tier.
- **API Server**: Runs on the Starter tier ($7/mo). This ensures the background scheduler (APScheduler) for cron jobs (RSS scraping, newsletter sending) is always running and not spun down by inactivity.
- **Ollama GPU**: Runs on a Pro plan ($85/mo + GPU hourly costs). It mounts a 10GB persistent disk (`/root/.ollama`) to store the downloaded LLM weights so you don't have to re-download the model on every deploy.

If you want to save costs, you can turn off or scale down the Ollama service when not actively running the ingestion pipelines.