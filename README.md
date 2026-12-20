# 🎁 Secret Santa, Sorted

> **Winter Hacks 2026** submission (WeMakeDevs × AWS Builder Center) — a private, fair, serverless-ready Secret Santa organizer.

---

## Introduction

I built **Secret Santa, Sorted** to take the stress, spreadsheets, and accidental spoilers out of organizing holiday gift exchanges.

Every winter, someone in a friend group, family, or office volunteers to coordinate Secret Santa—and almost every time, that organizer ends up knowing who got whom, chasing people for gift ideas, or scrambling when someone drops out at the last minute. My goal was to build a practical, privacy-conscious web application that keeps the festive spirit intact: everyone joins with a simple invite code, adds their own wishlist, and reveals only their own recipient when it is time to shop.

I developed this project for **Winter Hacks 2026**, organized by **WeMakeDevs** in collaboration with **AWS Builder Center**, with the goal of making the winter and festive season smoother and more enjoyable for groups of any size.

---

## Problem Statement

Organizing a Secret Santa exchange sounds simple until you try to run one fairly:

- **Spoiled privacy:** Traditional manual draws or shared spreadsheets force the organizer to see every pairing, taking away the surprise for the person doing the work.
- **Unfair or awkward matches:** Couples, roommates, or close family members often shouldn't draw each other, and reciprocal pairs (`Alice → Bob` and `Bob → Alice`) can feel less exciting.
- **Scattered wishlists & budgets:** Gift ideas and spending limits get lost across group chats.
- **Late dropouts:** If someone has to withdraw *after* names are drawn, most tools force the entire group to re-draw from scratch—ruining matches for people who may have already bought gifts.

---

## My Solution

Through **Secret Santa, Sorted**, I designed an end-to-end gift-exchange platform where:

1. **Privacy is enforced at the API level:** Assignments are stored per giver (`ASSIGN#<giverId>`) and are *never* returned in event summaries or participant lists—not even to the event organizer.
2. **A constraint-aware backtracking engine handles the draw:** Every participant gives and receives exactly one gift, self-assignments are impossible, restricted pairs are respected in both directions, and reciprocal pairs are avoided whenever a non-reciprocal solution exists.
3. **Late dropouts preserve existing matches:** If someone withdraws or is removed after the draw, my `reassign` algorithm keeps as many existing assignments intact as possible and only re-solves the broken links.
4. **Wishlists stay personal:** Each participant manages their own gift ideas (with optional notes and links), and only their assigned Secret Santa can see them after the draw.

---

## Key Features

- **Accounts & Profile Management:** Registration and sign-in with email/password, plus profile display-name updates and password changes.
- **Event Creation & Invite Codes:** Organizers set an event name, description, gift budget (`$1–$10,000`), and exchange date, and receive a unique 6-character invitation code.
- **Join & Manage Participants:** Participants join with the invite code (up to 50 participants per event). Events automatically lock to new joins once the draw is run.
- **Restricted Pairings:** Before the draw, organizers can add bidirectional restrictions between pairs of participants who must not be matched together.
- **Fair Randomized Draw:** Requires at least 3 participants. Uses randomized, most-constrained-first backtracking (`backend/src/assignment.py`) and validates the full bijection before persisting anything.
- **Private Gift-Tag Reveal:** After the draw, each participant opens their own "gift tag" view to reveal only their recipient, the event budget, exchange date, and that recipient's wishlist.
- **Private Wishlists:** Participants can add, edit, and delete up to 20 gift ideas per event, including optional descriptions and `http://`/`https://` links.
- **Graceful Late-Dropout Reassignment:** If a participant withdraws or is removed after the draw, the backend re-solves only the minimum number of affected assignments—or safely aborts without modifying data if restrictions make a valid reassignment impossible.
- **Event Lifecycle:** Organizers can track status (`Open` → `Drawn` → `Completed`), mark an event completed, or delete an event cleanly.
- **Built-in Security:**
  - Password hashing with `PBKDF2-SHA256` (210,000 iterations, per-user random 16-byte salt).
  - Signed `HS256` JWT session tokens (12-hour expiry) using Python's standard library.
  - Non-members receive `404 Not Found` on event endpoints so event existence is never leaked.
  - Strict input validation and URL scheme checks (`http://` / `https://` only) on wishlist links.

---

## How It Works

1. **Create an Event:** The organizer signs in, creates an event with a budget and exchange date, and copies the generated 6-character invite code.
2. **Join & Set Up:** Friends sign up or log in, join using the invite code, and add gift ideas to their private wishlists.
3. **Add Restrictions (Optional):** Before drawing names, the organizer pairs anyone who shouldn't draw each other (e.g., partners or roommates).
4. **Draw Names:** The organizer clicks **Draw names**. The backend computes and validates a complete Secret Santa assignment and marks the event as `Drawn`.
5. **Private Reveal:** Each participant opens **Reveal my recipient** to unwrap their gift tag and view their recipient's name and wishlist.
6. **Handle Dropouts (If Needed):** If someone withdraws after the draw, the backend automatically preserves unaffected matches and reassigns only what is broken, reporting how many assignments were kept vs. changed.

---

## Project Demonstration Video

I recorded a walkthrough video demonstrating **Secret Santa, Sorted** in action—covering account sign-in, event setup, restricted pairings, drawing names, private recipient reveal, security design, architecture, and the automated test suite.

- 🎬 **[Watch the Project Demonstration Video (`hackathon_demo_output/final_demo.mp4`)](hackathon_demo_output/final_demo.mp4)**
- Direct download / raw link: [final_demo.mp4](https://github.com/Barathraj009/Secret-Santa/blob/main/hackathon_demo_output/final_demo.mp4)

---

## Technology Stack

Every technology listed below is directly verified in the repository:

| Layer | Technologies Used |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS |
| **Backend** | Python 3.12 (AWS Lambda handler in `backend/src/app.py`; local HTTP adapter in `backend/local_server.py`) |
| **Database** | Amazon DynamoDB (single-table design via `boto3`), with a local JSON `FileStore` fallback (`STORE_BACKEND=file`) |
| **Infrastructure & Local AWS** | AWS SAM (`template.yaml` — API Gateway HTTP API, Lambda, DynamoDB), Docker Compose + LocalStack 3.8 |
| **Testing** | Python `unittest` (51 automated unit & API tests) |

---

## Architecture

```
React + Vite + TypeScript + Tailwind
               │
               ▼
   API Gateway (HTTP API)          [Locally: backend/local_server.py or sam local start-api]
               │
               ▼
   AWS Lambda (Python 3.12)        [backend/src/app.py -> service.py -> assignment.py]
               │
               ▼
   Amazon DynamoDB (Single Table)  [Locally: LocalStack :4566 or FileStore JSON fallback]
```

### Single-Table DynamoDB Schema

All entities live in one DynamoDB table (`pk`, `sk`):

- `USER#<userId>` / `PROFILE` — user profile & PBKDF2 password hash
- `EMAIL#<email>` / `EMAIL` — unique email lookup (written with `ConditionExpression` `if_absent=True`)
- `USER#<userId>` / `EVENT#<eventId>` — per-user event index
- `CODE#<code>` / `CODE` — unique 6-character invite code lookup
- `EVENT#<eventId>` / `META` — event metadata & status
- `EVENT#<eventId>` / `MEMBER#<userId>` — event participants
- `EVENT#<eventId>` / `RESTRICT#<a>#<b>` — restricted pairs
- `EVENT#<eventId>` / `ASSIGN#<giverId>` — private giver → recipient assignment
- `EVENT#<eventId>` / `WISH#<userId>#<wishId>` — participant wishlist items

### Project Structure

```text
secret-santa-sorted/
├── backend/
│   ├── src/
│   │   ├── app.py              # AWS Lambda router, JWT auth, CORS, error handling
│   │   ├── assignment.py       # Pure-Python backtracking draw & dropout reassignment engine
│   │   ├── security.py         # PBKDF2-SHA256 hashing & HS256 JWT tokens
│   │   ├── service.py          # Core business logic & authorization rules
│   │   ├── store.py            # DynamoStore (boto3) & FileStore (JSON) single-table abstraction
│   │   └── requirements.txt    # Empty for Lambda (boto3 provided by AWS runtime)
│   ├── tests/
│   │   ├── fake_dynamodb.py    # In-memory DynamoDB stand-in for offline testing
│   │   ├── test_api.py         # End-to-end API & authorization tests
│   │   ├── test_assignment.py  # Draw & dropout reassignment unit tests
│   │   └── test_dynamo_store.py# Full API suite + conditional writes/pagination on DynamoStore
│   ├── init_db.py              # Creates DynamoDB table & optional demo seed data
│   ├── local_server.py         # Local HTTP adapter wrapping the exact Lambda handler
│   └── requirements.txt        # Local dev dependency (boto3)
├── frontend/
│   ├── src/
│   │   ├── api.ts              # Fetch client & JWT session helper
│   │   ├── App.tsx             # Hash-routed React UI (Landing, Auth, Dashboard, Event, Wishlist, Reveal, Profile)
│   │   ├── index.css           # Tailwind styles & festive animations
│   │   └── main.tsx            # React entry point
│   ├── package.json
│   ├── tailwind.config.js
│   └── tsconfig.json
├── hackathon_demo_output/
│   └── final_demo.mp4          # Winter Hacks 2026 demonstration video
├── docker-compose.yml          # LocalStack 3.8 container for DynamoDB emulation
├── template.yaml               # AWS SAM template (HTTP API, Lambda, DynamoDB)
├── .env.example                # Environment variable template
├── env.json.example            # SAM local environment variable template
└── HACKATHON_DEMO.md           # Demo walkthrough notes
```

---

## AWS Integration

I designed the backend to follow AWS serverless patterns using **AWS SAM (`template.yaml`)**:

- **Amazon API Gateway (HTTP API):** Routes `ANY /{proxy+}` to the Lambda function with `ThrottlingBurstLimit: 50` and `ThrottlingRateLimit: 25`.
- **AWS Lambda (`ApiFunction`):** Python 3.12 runtime (`backend/src/app.py`), 256 MB memory, 15s timeout, using `NoEcho` `JwtSecret` parameter and configurable `CorsOrigin`.
- **Amazon DynamoDB (`Table`):** Single-table `PAY_PER_REQUEST` billing, server-side encryption (`SSEEnabled: true`), and least-privilege `DynamoDBCrudPolicy`.
- **LocalStack Emulation:** `docker-compose.yml` runs `localstack/localstack:3.8` (`SERVICES=dynamodb`) so `DynamoStore` exercises the real `boto3` code path locally via `DYNAMODB_ENDPOINT`.

> **Transparency note:** The frontend (`frontend/dist`) is a static Vite/React SPA not provisioned by `template.yaml`; for cloud hosting it can be deployed to Amazon S3 + CloudFront (or any static host) with `VITE_API_URL` set to the SAM `ApiUrl` output. Local development and testing were run using the 51-test suite, `FileStore`, `DynamoStore`, and LocalStack rather than a live production AWS account.

---

## Installation and Setup

### Prerequisites

- **Python 3.12+**
- **Node.js 20+**
- **Docker Desktop** *(optional — only needed for Option A with LocalStack)*

### 1. Backend Setup

**Option A: With LocalStack (DynamoDB emulation)**

```powershell
copy .env.example .env
docker compose up -d                      # Starts LocalStack DynamoDB on :4566
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python init_db.py --seed                  # Creates table + demo event & users
python local_server.py                    # Starts API on http://localhost:3001
```

**Option B: Zero-Docker Fallback (JSON FileStore)**

1. Copy `.env.example` to `.env`.
2. Set `STORE_BACKEND=file` and remove the `DYNAMODB_ENDPOINT` line.
3. Run:
   ```powershell
   cd backend
   python init_db.py --seed
   python local_server.py
   ```

### 2. Frontend Setup

In a second terminal:

```powershell
cd frontend
npm install
npm run dev                               # Starts Vite dev server on http://localhost:5173
```

### Demo Accounts (Seeded by `--seed`)

- **Password for all demo users:** `Passw0rd1`
- **Organizer:** `alice@demo.test`
- **Participants:** `bob@demo.test`, `carol@demo.test`, `dave@demo.test`, `erin@demo.test`

### 3. Running Tests

```powershell
cd backend
python -m unittest discover -s tests -v   # Runs all 51 backend & DynamoStore tests
```

```powershell
cd frontend
npm run typecheck                         # Runs TypeScript type checking
```

### 4. Optional AWS SAM Deployment

```powershell
sam build
sam deploy --guided --parameter-overrides JwtSecret=<long-random-string> CorsOrigin=https://your-frontend-url
```

Then build the frontend with `VITE_API_URL=<ApiUrl output>` and host `frontend/dist/`.

---

## Future Improvements

While the core Secret Santa workflow, privacy model, constraint solver, dropout reassignment, and AWS SAM infrastructure are implemented and tested, here are features I would like to add next:

- Automated email or notification reminders when names are drawn or an exchange date approaches.
- Live cloud deployment pipeline (hosting the frontend on S3/CloudFront alongside the SAM backend).
- Support for multiple currencies and optional anonymous Q&A between a Secret Santa and their recipient.

---

## Hackathon Information

- **Event:** Winter Hacks 2026 — WeMakeDevs × AWS Builder Center
- **Official Event Page:** [https://www.wemakedevs.org/aws/winter](https://www.wemakedevs.org/aws/winter)
