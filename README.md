# AI-Powered Transaction Processing Pipeline



An async backend pipeline that ingests messy financial transaction CSVs, cleans and

validates them, flags anomalies, classifies uncategorized spending using an LLM

(Gemini), and produces a structured narrative summary -- all retrievable via a

polling API.



Built with \*\*FastAPI\*\*, \*\*Celery\*\*, \*\*Redis\*\*, \*\*PostgreSQL\*\*, and \*\*Google Gemini\*\*,

fully containerized with \*\*Docker Compose\*\*.



\## How it works



1\. A CSV is uploaded via `POST /jobs/upload`. The API validates headers, persists a

&#x20;  `Job` record, and enqueues a Celery task -- the HTTP request returns immediately

&#x20;  with a `job\_id`.

2\. A Celery worker picks up the job and:

&#x20;  - \*\*Cleans\*\* the data (normalizes 3 different date formats to ISO 8601, strips

&#x20;    currency symbols, fixes casing, fills missing categories, drops exact duplicates)

&#x20;  - \*\*Detects anomalies\*\* (transactions over 3x an account's median spend, USD

&#x20;    transactions on domestic-only merchants, and rows already flagged `SUSPICIOUS`

&#x20;    in the source data)

&#x20;  - \*\*Classifies\*\* any still-uncategorized transactions via a single batched Gemini

&#x20;    call (not one call per row)

&#x20;  - \*\*Summarizes\*\* the whole job via one more Gemini call, producing a structured

&#x20;    narrative and risk level

&#x20;  - Persists everything to PostgreSQL and marks the job `completed`

3\. The client polls `GET /jobs/{job\_id}/status` until it's done, then fetches the

&#x20;  full result via `GET /jobs/{job\_id}/results`.



If either Gemini call fails, it's retried up to 3 times with exponential backoff.

If it still fails after that, the affected rows are marked `llm\_failed: true` and

the job completes anyway -- a flaky LLM call never takes down the whole pipeline.


## Architecture diagram

[View the full architecture diagram]

(https://viewer.diagrams.net/?tags=%7B%7D&lightbox=1&highlight=0000ff&edit=_blank&layers=1&nav=1&title=architecture.drawio&dark=auto#Uhttps%3A%2F%2Fdrive.google.com%2Fuc%3Fid%3D1CsQC4INwypY_DE8JC2Kv1sgNWFITtGZy%26export%3Ddownload)

The diagram traces the exact path a single request takes: upload -> FastAPI
validation -> Job persisted to PostgreSQL -> CSV saved to a shared volume ->
task enqueued on Redis -> Celery worker dequeues -> cleaning -> anomaly
detection -> batched Gemini classification -> Gemini narrative summary ->
results written back to PostgreSQL -> client polls status/results.



\## Tech stack



| Layer | Choice | Why |

|---|---|---|

| API | FastAPI | Async-native, automatic OpenAPI docs, Pydantic validation |

| Database | PostgreSQL + SQLAlchemy (async) + Alembic | Versioned schema, async-safe for the API layer |

| Job queue | Celery + Redis | Built-in retry/backoff maps directly onto the spec's requirements |

| LLM | Gemini 2.5 Flash (free tier) | Fast, free-tier eligible, structured JSON output via `response\_schema` |

| Containerization | Docker Compose | Single-command startup, no manual setup |



\## Prerequisites



\- Docker and Docker Compose installed and running

\- A free Gemini API key from \[Google AI Studio](https://aistudio.google.com/apikey)



\## Setup



```bash

git clone https://github.com/VaibhavXBhardwaj/ai-transaction-pipeline.git

cd ai-transaction-pipeline

cp .env.example .env

```



Open `.env` and set `GEMINI\_API\_KEY` to your real key. No other values need to

change for local use.



```bash

docker compose up --build

```



This starts 4 containers: `postgres`, `redis`, `api`, and `worker`. Once it's up,

apply the database migrations (only needed once, on first run):



```bash

docker compose exec api alembic upgrade head

```



The API is now available at `http://localhost:8002`. Interactive docs (Swagger UI)

are at `http://localhost:8002/docs`.



> \*\*Note on ports:\*\* Postgres is exposed on host port `5436`, Redis on `6383`, and

> the API on `8002` (not the usual 5432/6379/8000) to avoid clashing with other

> services that might already be running locally. These are host-side mappings

> only -- containers talk to each other on the standard ports internally.



\## API Reference



\### Upload a CSV



```bash

curl -X POST "http://localhost:8002/jobs/upload" \\

&#x20; -F "file=@transactions.csv"

```



Response:

```json

{"job\_id": "22e93a70-1b67-486a-8abc-da69e557c435", "status": "pending"}

```



\### Check job status



```bash

curl http://localhost:8002/jobs/22e93a70-1b67-486a-8abc-da69e557c435/status

```



Response (once completed):

```json

{

&#x20; "job\_id": "22e93a70-1b67-486a-8abc-da69e557c435",

&#x20; "filename": "transactions.csv",

&#x20; "status": "completed",

&#x20; "row\_count\_raw": 95,

&#x20; "row\_count\_clean": 85,

&#x20; "created\_at": "2026-06-22T10:04:08.120428Z",

&#x20; "completed\_at": "2026-06-22T10:04:22.161951Z",

&#x20; "error\_message": null,

&#x20; "summary": {

&#x20;   "total\_spend\_inr": 1339923.0,

&#x20;   "total\_spend\_usd": 74185.14,

&#x20;   "anomaly\_count": 18,

&#x20;   "risk\_level": "medium"

&#x20; }

}

```



\### Get full results



```bash

curl http://localhost:8002/jobs/22e93a70-1b67-486a-8abc-da69e557c435/results

```



Returns the full cleaned transaction list, the anomalies subset, a per-category

spend breakdown, and the LLM-generated narrative summary.



\### List all jobs



```bash

curl http://localhost:8002/jobs

curl "http://localhost:8002/jobs?status=completed"

```



\## Project structure

app/

├── api/          FastAPI route handlers (thin -- HTTP concerns only)

├── core/         Settings/config, loaded once from environment variables

├── db/           SQLAlchemy session setup (async for API, sync for worker)

├── models/       SQLAlchemy ORM models: Job, Transaction, JobSummary

├── schemas/      Pydantic request/response schemas

├── services/     Business logic: cleaning, anomaly detection, LLM calls

│                 (independent of both FastAPI and Celery -- directly testable)

└── workers/      Celery app + task definitions

alembic/          Database migrations

docker/           Dockerfile (shared by api and worker services)

The cleaning, anomaly detection, and LLM logic live in `app/services/`, completely
decoupled from both the API and the worker. Either one could call these functions
directly -- this is what makes the business logic testable in isolation, which is
how it was actually verified during development.

## Known data quirks handled

The provided `transactions.csv` (and presumably any similar file) contains:

- **3 distinct date formats**, not 2 as commonly described: `DD-MM-YYYY`,
  `YYYY/MM/DD`, and already-ISO `YYYY-MM-DD`
- **Exact duplicate rows** (10 out of 95 in the sample file)
- Inconsistent casing on `currency` and `status`
- A handful of rows with a `$` prefix on `amount` instead of a plain number
- Blank `category` values, resolved by LLM classification
- A `notes` column that sometimes pre-flags transactions as `SUSPICIOUS` -- this
  signal is used directly as an additional anomaly rule, beyond the two explicitly
  specified (3x-median outliers and USD-on-domestic-merchant)

## License

MIT -- see [LICENSE](LICENSE).