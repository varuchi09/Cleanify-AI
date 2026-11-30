# 🚀 Free Tier Deployment Guide

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        VERCEL (Free)                        │
│  ┌─────────────────────────────────────────────────────┐   │
│  │           Next.js Frontend (Static + SSR)           │   │
│  │  - Auto-deploys from GitHub on push to main         │   │
│  │  - Edge functions for API routes                    │   │
│  │  - Global CDN, SSL, custom domains                  │   │
│  └─────────────────────────────────────────────────────┘   │
│                          │                                   │
│                    API Calls (HTTPS)                         │
│                          ▼                                   │
└─────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                    RAILWAY / RENDER (Free)                  │
│  ┌─────────────────────────────────────────────────────┐   │
│  │           FastAPI Backend (Python 3.11)             │   │
│  │  - 500 hrs/mo free (Railway) or 750 hrs/mo (Render) │   │
│  │  - Persistent storage for uploaded files            │   │
│  │  - Auto-deploys from GitHub on push to main         │   │
│  │  - Custom domains, SSL, env vars                    │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

---

## 📦 Backend Deployment (Choose One)

### Option A: Railway (Recommended - Easier)

1. **Push to GitHub** (already done)
2. **Go to** [railway.app](https://railway.app) → "Start a New Project" → "Deploy from GitHub repo"
3. **Select** your `ai_datacleaning_assistant` repo
4. **Configure:**
   - Root Directory: `backend`
   - Railway auto-detects Python + `railway.json`
5. **Add Environment Variables** in Railway Dashboard → Variables:
   ```
   OPENROUTER_API_KEY=your_key_from_openrouter.ai
   OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
   ```
6. **Deploy** → Get URL like `https://ai-datacleaning-backend.up.railway.app`

### Option B: Render (More Free Hours)

1. **Go to** [render.com](https://render.com) → "New +" → "Web Service"
2. **Connect** GitHub repo → Select `ai_datacleaning_assistant`
3. **Configure:**
   - Root Directory: `backend`
   - Runtime: Python 3
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Plan: Free
4. **Add Environment Variables** in Render Dashboard:
   ```
   OPENROUTER_API_KEY=your_key_from_openrouter.ai
   OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
   PYTHON_VERSION=3.11.0
   ```
5. **Deploy** → Get URL like `https://ai-datacleaning-backend.onrender.com`

---

## 🌐 Frontend Deployment (Vercel)

1. **Go to** [vercel.com](https://vercel.com) → "Add New..." → "Project"
2. **Import** your GitHub repo `ai_datacleaning_assistant`
3. **Configure:**
   - Framework Preset: Next.js (auto-detected)
   - Root Directory: `frontend`
   - Build Command: `npm run build` (default)
   - Output Directory: `.next` (default)
4. **Environment Variables** (in Vercel Dashboard → Settings → Environment Variables):
   ```
   NEXT_PUBLIC_BACKEND_URL=https://your-backend-url.railway.app
   # or
   NEXT_PUBLIC_BACKEND_URL=https://your-backend-url.onrender.com
   ```
5. **Deploy** → Get URL like `https://ai-datacleaning-assistant.vercel.app`

---

## 🔧 Local Development with Production Backend

```bash
# Frontend
cd frontend
cp .env.example .env.local
# Edit .env.local with your deployed backend URL
NEXT_PUBLIC_BACKEND_URL=https://your-backend.railway.app
npm run dev

# Backend (optional - for local backend dev)
cd backend
cp .env.example .env
# Edit .env with your OpenRouter key
OPENROUTER_API_KEY=your_key
uvicorn app.main:app --reload --port 8000
```

---

## ⚠️ Free Tier Limitations & Workarounds

| Limitation | Workaround |
|------------|------------|
| **Railway: 500 hrs/mo** | Sleeps after inactivity; wakes on request (~10s cold start) |
| **Render: 750 hrs/mo** | Spins down after 15min inactivity; ~30s cold start |
| **Vercel: 100GB bandwidth** | Sufficient for typical usage |
| **No persistent DB** | Use in-memory storage (current) or add PostgreSQL (free on both) |
| **File upload size** | Vercel: 4.5MB limit; Use backend direct upload for large files |

---

## 📝 Production Checklist

- [ ] Backend deployed on Railway/Render
- [ ] `OPENROUTER_API_KEY` set in backend env vars
- [ ] Frontend deployed on Vercel
- [ ] `NEXT_PUBLIC_BACKEND_URL` set in Vercel env vars (points to backend)
- [ ] CORS updated in backend `config.py` to allow Vercel domain
- [ ] Custom domains configured (optional)
- [ ] Health check endpoint responding: `GET /api/v1/health`

---

## 🔄 Auto-Deploy on Push

Both Vercel and Railway/Render auto-deploy on push to `main`:

```bash
git add .
git commit -m "feat: new feature"
git push origin main
# → Both frontend & backend rebuild & deploy automatically
```

---

## 🐛 Troubleshooting

**CORS Errors:**
- Update `BACKEND_CORS_ORIGINS` in backend `.env` to include your Vercel URL
- Redeploy backend

**Backend Cold Start:**
- First request after inactivity takes 10-30s
- Consider adding a cron job to ping `/api/v1/health` every 10min

**Large File Uploads:**
- Vercel limits to 4.5MB
- For larger files: upload directly to backend from frontend (bypass Vercel)

**Environment Variables Not Working:**
- Ensure `NEXT_PUBLIC_` prefix for frontend vars
- Redeploy after adding vars in dashboard