# Leadscope

Paste a LinkedIn profile (or import a CSV) and get a fit score, a plan, and ready-to-send messages. The Today list tells you who to contact next and when to follow up.

LinkedIn is never scraped or automated. You paste profile text and send invites and messages yourself. The tool queues them and has the text ready.

## Run with Docker

1. Copy `.env.example` to `.env`. Set `SECRET_KEY` (long random string).
2. `docker compose up --build`
3. Open http://localhost:3000, create your account (the first account is the owner), follow the setup, then add a lead.
4. In Settings, add an OpenAI or Anthropic key (and optionally an Apollo key). Without a key the app runs in demo mode with template output.

## Run for development

Backend (Python 3.12+). Tests need no database; they use an in-memory stand-in. To run the app you need a MongoDB (`docker run -p 27017:27017 mongo:7`).

    cd backend
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt
    uvicorn app.main:app --reload --port 8000
    pytest -q

Frontend (Node 20+):

    cd frontend
    npm install
    npm run dev

The frontend proxies `/api/*` to `http://localhost:8000`. Set `BACKEND_URL` to change that.

## Notes

- Accounts: email and password. Each account has its own profile, leads, messages and AI keys, kept in MongoDB and locked to that account at the database layer (see `backend/app/store.py`).
- Database: MongoDB 6 or newer. Docker runs its own. For Render or any host, use MongoDB Atlas and set `MONGODB_URI` (an Atlas "mongodb+srv://" string), and allow the host's IPs in Atlas Network Access.
- Moving from the old Postgres version: leave your old `DATABASE_URL` set once. On first start with an empty MongoDB it is read (never changed) and copied over. Then remove it.
- Backups: use Atlas backups, or `mongodump` for a self-hosted database.
- Stage and next step are derived from what you record (invite sent, accepted, email sent, replied). They are not edited by hand.
- Apollo: phone numbers are not fetched. Check Apollo's API terms before offering this tool to other people.
- The product name "Leadscope" is a placeholder. Change it in `frontend/src/lib/brand.ts`.
