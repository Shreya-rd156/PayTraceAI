# PayTrace

PayTrace finds payments that don't match, explains why, and asks a person
before fixing them.

A shop's orders, payment gateway records and bank settlements don't always
agree. SQL rules settle the easy cases. An AI agent investigates only the
unclear ones, shows its evidence and proposes a correction. A reviewer approves
or rejects it.

All data is synthetic and all refunds are simulated.

**Live demo:** https://paytrace-lovat.vercel.app

The free backend sleeps when nobody uses it, so the first visit can take about a
minute. Press **Try a broken payment** to watch the agent work. Approving needs a
reviewer login.

## Architecture

```mermaid
flowchart TD
    Browser --> Next[Next.js website]
    Next --> API[FastAPI backend]
    API --> Rules[SQL matching engine]
    API --> Agent[LangGraph agent]
    API --> Approve[Approval service]
    Rules -->|easy case| Proposal
    Rules -->|unclear case| Agent
    Agent -->|cause, evidence, action| Proposal
    Agent -->|weak evidence| Person[Not sure: a person checks]
    Proposal --> Reviewer{Reviewer}
    Reviewer -->|approve| Approve
    Reviewer -->|reject| Closed
    Approve -->|once only| DB[(PostgreSQL)]
    Agent -.->|read only| DB
```

## What makes it safe

- **The agent can only read.** It uses its own PostgreSQL login, which may read
  three tables and change nothing.
- **The model never decides an amount.** It names an action and a record. The
  backend works out the amount from the database.
- **Every answer is checked.** If the evidence was never looked up, or the
  records don't support the action, the result becomes "not sure".
- **A refund can never run twice.** A unique key in the database blocks it, even
  after a retry, a crash or two clicks at the same moment.
- **A crash loses no finished step.** LangGraph saves its state after every step,
  and the backend continues unfinished runs when it starts.
- **Spending is capped** per run, per day and per evaluation.

## Measured results

| Method | Correct on 40 final cases | Cost per case | Time per case |
| --- | --- | --- | --- |
| SQL rules only | 31/40 (77.5%) | $0 | No model calls |
| Single LLM prompt | 38/40 (95.0%) | $0.0008 | 1.7 s |
| Agent | 38/40 (95.0%) | $0.0021 | 3.5 s |

Measured on 25 and 26 December 2026 with `gemini-3.5-flash-lite`. The runs used
the free tier, so the costs are worked out from the paid prices. Times leave out
the pauses that keep us under the free tier's limit.

**What this shows:** the model beat the rules, but the agent did not beat a
single prompt. It got the same number right, cost about 2.7 times as much and
took about twice as long. On cases this small, one prompt with the right records
is enough.

The prompts and lookups were improved using 60 separate practice cases, where
both model methods ended at 60/60. The 40 final cases were scored once, after
all changes were finished.

An answer is correct only if the cause and the action are both right.

## Known limitations

- The data is synthetic, and the same person wrote the error cases and the
  rules. Real payments are messier, so real accuracy would probably be lower.
- With 40 final cases, one case is worth 2.5 points. Small differences between
  methods prove little.
- PayTrace opens one case per order and refunds a payment at most once.
- Customer underpayments and foreign currencies are not covered.
- It is built for one backend process. Several processes would need a job queue.
- The login limit is kept in memory, so it resets when the backend restarts.

## Run it on your computer

You need Docker Desktop.

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m datagen.generate
docker compose exec backend python -m app.matching.engine
docker compose exec backend python -m app.agent.runner --limit 10
docker compose exec backend python -m scripts.create_reviewer
```

Open http://localhost:3000.

## Deployment

| Part | Host | Notes |
| --- | --- | --- |
| Website | Vercel | Root directory `frontend`, with `BACKEND_URL` set |
| Backend | Render | Docker, root directory `backend`, health check `/api/health` |
| Database | Neon | Filled by `deploy/copy_to_neon.sh` |

The deployed backend never receives the database owner's password.

## Tests

```bash
docker compose exec backend pytest
```

The tests use a separate database and a free mock model.

## Evaluation

Set `LLM_PROVIDER=real` in `.env` first. The mock model's scores mean nothing.

```bash
docker compose exec backend python -m evaluation.run --split dev
docker compose exec backend python -m evaluation.run --split test --confirm-final
```
