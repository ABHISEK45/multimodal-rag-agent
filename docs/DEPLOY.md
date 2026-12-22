# Deploy (free plans)

Three pieces: a Neon Postgres database, the FastAPI backend as a Render Web Service, and the React frontend as a Render Static Site. Use the Singapore region for both Render services so they sit next to the database.

## 1. Neon (database)

The project `multimodal-rag` (region AWS Asia Pacific, Singapore) already exists, with the `vector` extension, the `chunks` table and its indexes created. The backend also creates them on startup if they are missing.

1. Open the [Neon console](https://console.neon.tech), select **multimodal-rag**, and click **Connect**.
2. Choose branch `main` (the default), database `neondb`, role `neondb_owner`.
3. Turn **Connection pooling** off and copy the direct connection string. It looks like `postgresql://neondb_owner:...@ep-....ap-southeast-1.aws.neon.tech/neondb?sslmode=require`. (The direct connection keeps the `SET hnsw.iterative_scan` used by search on the same session as the query.)
4. Keep it for `DATABASE_URL` below. Don't commit it.

## 2. Render Web Service (backend)

1. In the [Render dashboard](https://dashboard.render.com): **New → Web Service**, connect GitHub, pick `ABHISEK45/multimodal-rag-agent`.
2. Settings:
   - **Name:** `multimodal-rag-api` (any name; the URL is `https://<name>.onrender.com`, sometimes with a short suffix Render adds, so copy it from the service page)
   - **Region:** Singapore
   - **Branch:** `main`
   - **Root Directory:** `backend`
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Instance Type:** Free
3. **Environment variables:**
   - `PYTHON_VERSION` = `3.11.18`
   - `GEMINI_API_KEY` = your Gemini key
   - `DATABASE_URL` = the Neon string from step 1
   - `FRONTEND_URL` = leave for now; set it after step 3
   - Optional: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`
4. Under **Advanced**, set **Health Check Path** to `/health`. Create the service.
5. When the deploy is live, open `https://<name>.onrender.com/providers`. It should return `[{"id":"gemini",...}]`.

## 3. Render Static Site (frontend)

1. **New → Static Site**, same repository.
2. Settings:
   - **Name:** `multimodal-rag` (the URL is `https://<name>.onrender.com`, sometimes with a short suffix; copy it from the site page)
   - **Branch:** `main`
   - **Root Directory:** `frontend`
   - **Build Command:** `npm ci && npm run build`
   - **Publish Directory:** `dist`
3. **Environment variables:**
   - `NODE_VERSION` = `22.23.5`
   - `VITE_API_URL` = the backend URL from step 2, e.g. `https://multimodal-rag-api.onrender.com` (no trailing slash). It is baked in at build time, so redeploy the site if it changes.
4. Create the site.

## 4. Connect them

1. In the backend service, set `FRONTEND_URL` to the static site's URL, e.g. `https://multimodal-rag.onrender.com` (no trailing slash). Save; Render redeploys.
2. Open the static site, click **Try a sample document**, and ask "How much thrust does the SLS Block 1 produce at launch?". You should get a cited answer with page 2 as the source.
3. Put the site URL in the README's **Live demo** line.

## Notes

- The free web service sleeps after a period without traffic; the first request afterwards is slow, and the page shows a note while it waits.
- Both services deploy automatically when `main` changes.
- Never commit `.env` files or keys; set them only in the Render dashboard.
