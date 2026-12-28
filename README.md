# Healthcare RAG Assistant

Ask a clinic's documents a question in plain English. Every answer links to the page it came from, with
the exact sentence highlighted. If the documents don't have the answer, it says so.

![An answer next to the highlighted page](docs/screenshot.png)

![The front page](docs/front.png)

This is a portfolio project. It is not medical advice, and it must not be used with real patient data.

## The documents

| Documents | Pages | Where they come from |
| --- | --- | --- |
| 6 clinic procedures | 15 | Made up for this project (`backend/samples/build_clinic.py`) |
| Vaccine Storage and Handling Toolkit, 2026 | 41 | [CDC](https://stacks.cdc.gov/view/cdc/258326) |
| Infection Prevention for Outpatient Settings, 2016 | 44 | [CDC](https://stacks.cdc.gov/view/cdc/257020) |
| Summary of the HIPAA Privacy Rule, 2003 | 25 | [HHS](https://www.hhs.gov/sites/default/files/privacysummary.pdf) |
| Bloodborne Pathogen Exposure Incidents, 2011 | 2 | [OSHA](https://www.osha.gov/sites/default/files/publications/bbfact04.pdf) |

The last four are real US government documents. `python samples/sources.py` checks that the copies here match
the ones the test questions were written for. The agencies have no connection to this project.

## Run it

You need Python 3.11+ and Node 22.12+. You don't need Docker or a database: a private Postgres with vector
search installs with pip.

On some Linux computers that Postgres stops with "server closed the connection unexpectedly", because it needs a
CPU with AVX-512. If so, set `DATABASE_URL` in `backend/.env` to any other Postgres with pgvector.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m app.seed               # adds the documents and prints the password
uvicorn app.main:app --reload --reload-dir app
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev                      # open http://localhost:5173
```

Sign in as `staff@example.com` or `manager@example.com`.

It starts in demo mode, with no AI: it finds sentences by matching words. For real answers, copy
`backend/.env.example` to `backend/.env` and follow the notes in it. Any server that speaks the OpenAI format
works. The two set up there are Cloudflare Workers AI (hosted, large models, free daily amount) and Ollama
(runs on your own machine).

To put it online for free, see [docs/deploy.md](docs/deploy.md).

## Signing in

| Way in | Who it is for | What they can do |
| --- | --- | --- |
| Google | People who want to keep their questions | Staff. Managers if their email is in `MANAGER_EMAILS` |
| Look around | Visitors, when `GUEST_ACCESS=true` | Read as staff or as a manager. They can't add or delete documents |
| Password | The site owner | Set up by `app.seed` |

## From commit to live site

Every push runs the tests, then builds the real container, starts it next to a real Postgres and visits it with
`backend/smoke.py`. Render waits for all of that to pass before it updates the live site. `render.yaml` describes
both services. After a deploy, the "Check live site" action runs the same visit against the public address.

## How it works

```mermaid
flowchart LR
  Q[Question] --> S[Search by words and by meaning]
  S --> P[(Postgres hides pages this person may not see)]
  P --> W[AI drafts short claims, each with a quote]
  W --> C{Is the quote really on the page? Do the numbers match?}
  C -- no --> R[Drop the claim. Try once more if none are left]
  C -- yes --> A[Answer with the sentence highlighted]
```

| File | Job |
| --- | --- |
| `backend/app/reading.py` | Reads PDFs and cuts pages into passages |
| `backend/app/search.py` | Word search, meaning search, and joining the two |
| `backend/app/answer.py` | The main flow, and the code that checks every quote |
| `backend/app/ai.py` | Talks to the AI models |
| `backend/app/db.py` | Tables, and the Postgres rules for who can read what |
| `backend/app/auth.py` | Google sign-in, passwords, visitors and limits |
| `frontend/src/App.tsx` | The pages, and who may open each one |

### Four choices worth knowing

- **The AI is not trusted to cite.** Code checks that each quote is really on the page and that every
  number in the sentence is in the quote. Anything that fails is dropped before a person sees it.
- **Access is enforced by Postgres.** Searches run as a database role that can only read, and row level
  security hides restricted documents from it. A search that forgets to filter still can't leak a page.
- **A passage never crosses a page.** So every citation has one exact page number.
- **Old documents carry a warning.** A real quote from a 2003 document can still be out of date.

The reasons, the options turned down and the measurements are in [docs/decisions.md](docs/decisions.md).

## Accuracy

There are 60 questions with known answers, 30 on the clinic documents and 30 on the real ones. Another 24 are
held back and must never be used for tuning. Eight of the 60, and four of the 24, can't be answered from the
documents.

**Search,** tested on its own, because a wrong answer often starts with a wrong page. "Right page in the top
5", with a small open search model (Universal Sentence Encoder Lite):

| Version | Clinic, 26 | Public, 26 | Held back, 20 |
| --- | --- | --- | --- |
| First version | 23 | 19 | not run |
| With our own word ranking (BM25) | 25 | 24 | 19 |

The held-back questions were run once, after all changes.

**Answers without any AI** (demo mode): 18 of 60 correct, 6 wrong, 36 not answered. That is the score to beat.

**Answers with a real AI model:** not measured yet.

```bash
cd backend
python -m evals.run search
python -m evals.run answers
python -m evals.compare search --models @cf/baai/bge-m3 @cf/qwen/qwen3-embedding-0.6b
python -m evals.compare answers --models @cf/openai/gpt-oss-120b @cf/google/gemma-4-26b-a4b-it
```

## Tests

```bash
cd backend && pytest             # uses its own empty database, never yours
cd frontend && npm test
```

## Limits

- The check proves the quote is real. It can't prove that the AI understood it, so the page is always shown.
- A correct answer can leave out a condition. On the 60 test questions, about 1 in 6 correct answers did. For
  example, "refills take up to 3 business days" leaves out that urgent ones are answered the same day. The others
  were about calling after a hospital stay, booking an interpreter, nurse approvals, late patients, temperature
  logs, counting stock, infection training, masks and power strips. Read the highlighted page before acting.
- Scanned PDFs have no text to read. They are refused with a message.
- Every search looks at every passage. That is fine for a clinic, not for millions of pages.
- Complex page layouts can lose or mix up text. Side boxes in the CDC toolkit are read out of order.
- The prompt is sized for a 4,096-token model with English text. Other languages can need more room.
- Sign-in and visitor limits use the visitor's IP address. Behind a proxy, set `CLIENT_IP_HEADER` to a header
  the host always overwrites. If a visitor can set it, they can get around the limits.
- Saved answers live in memory, so they are lost when the app restarts.

## Credit

The idea comes from [Onyx](https://github.com/onyx-dot-app/onyx), an open source knowledge assistant. The
code here is written from scratch, and is far smaller.
