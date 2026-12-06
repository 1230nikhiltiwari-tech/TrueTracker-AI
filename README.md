# True Tracker — Student Intelligence & Productivity Platform

True Tracker is a full-stack academic command center. It helps students organize subjects, break them into topics, track assignments, log study sessions, build goals, keep notes, review learning analytics and receive personalized study coaching.

## Why this is a strong portfolio project

- Multi-user authentication with password hashing and session protection
- Relational data model using SQLite and foreign-key constraints
- REST-style JSON API with validation and user-scoped data access
- Responsive SaaS-style dashboard and interactive client-side UI
- Pomodoro timer with persisted focus sessions
- Topic confidence and completion tracking
- Study analytics, task prioritization and weekly goals
- AI coach integration with an honest offline fallback
- Personal data export as JSON

> A project alone cannot guarantee a particular salary or placement. Its value comes from understanding the architecture, testing it, deploying it, and being able to explain the engineering decisions in an interview.

## Quick start (Windows)

1. Install Python 3.10 or newer.
2. Extract this project folder.
3. Open a terminal inside `TrueTracker`.
4. Create and activate a virtual environment:

```powershell
py -m venv .venv
.venv\Scripts\activate
```

5. Install dependencies:

```powershell
pip install -r requirements.txt
```

6. Copy `.env.example` to `.env`. Set a strong `SECRET_KEY` and add your `OPENAI_API_KEY` to activate real AI coaching and personalized AI recommendations. The app also runs without a key using its clearly labelled local recommendation fallback. This fallback is rule-based, not generative AI. `python-dotenv` is included, so `.env` is loaded automatically. Alternatively, set environment variables in PowerShell:

```powershell
$env:SECRET_KEY="use-a-long-random-secret"
$env:OPENAI_API_KEY="your-api-key"
```

7. Start the app:

```powershell
python app.py
```

8. Open http://127.0.0.1:5000 and create your account.

The SQLite database (`true_tracker.db`) is created automatically on first run.

## Main workflows

1. Register and sign in.
2. Add subjects, then add topics under each subject.
3. Update topic status and confidence as you learn.
4. Add tasks with priorities and due dates.
5. Use Focus Room or manually log a study session.
6. Set weekly goals and log progress.
7. Save revision notes.
8. Review Today’s Recommendations and ask the AI Study Coach for a plan or prioritization advice.
9. Review analytics and export your data.

## AI configuration

Set `OPENAI_API_KEY` in the process environment and optionally `OPENAI_MODEL` (default: `gpt-4o-mini`). The AI Study Coach and Today's Recommendations send the signed-in student's relevant subjects, topic confidence, unfinished work, deadlines and study history to the configured OpenAI model. If the key is missing or the provider is unavailable, the app clearly labels its local rule-based recommendations as a fallback; it never pretends these are AI-generated.

Never commit API keys or `.env` files to Git.

## API overview

All `/api/*` endpoints except `/api/overview` require an authenticated session.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/overview` | Dashboard summary and recent activity |
| GET/POST | `/api/subjects` | List and create subjects |
| GET/POST | `/api/topics` | List and create topics |
| PATCH/DELETE | `/api/topics/:id` | Update or delete a topic |
| POST | `/api/tasks` | Create a task |
| PATCH/DELETE | `/api/tasks/:id` | Update or delete a task |
| POST | `/api/sessions` | Log a study session |
| GET/POST | `/api/notes` | List and create notes |
| DELETE | `/api/notes/:id` | Delete a note |
| POST | `/api/goals` | Create a goal |
| PATCH | `/api/goals/:id` | Increment goal progress |
| GET | `/api/recommendations` | Generate data-based daily recommendations |
| POST | `/api/coach` | Get personalized coaching |
| GET | `/api/export` | Export user data |
| GET | `/health` | Health check |

## Before public deployment

This starter is designed for local development and portfolio demonstration. Before exposing it publicly:
- Use a production WSGI server (for example Gunicorn or Waitress), HTTPS and secure cookie settings.
- Add CSRF protection, login rate limiting, email verification and password reset.
- Move from SQLite to PostgreSQL for concurrent production workloads.
- Add automated unit/integration tests and CI.
- Add database migrations, structured logging and monitoring.
- Review privacy, retention and AI-provider data handling.
- Set a stable secret key through the deployment environment.

## Suggested next portfolio upgrades

- Calendar sync and timetable import
- Spaced-repetition scheduler (SM-2 or FSRS)
- PDF notes ingestion with retrieval-augmented generation
- Exam readiness prediction with transparent, explainable signals
- PWA/offline support and notification reminders
- Instructor/mentor view with explicit student consent

## License

MIT — add your own author and repository details before publishing.
