# Secret Santa, Sorted: Winter Hacks 2026

## Problem
Gift exchanges get messy: different budgets, private wishlists, couples who shouldn't draw each other, and people who drop out after names are drawn.

## Solution
A web app that automates the whole flow while keeping assignments secret, even from the organizer. Each person sees only their own recipient and that person's wishlist.

## Architecture
```
React/Vite/TS/Tailwind  ->  API Gateway (HTTP API)  ->  Lambda (Python, one router)  ->  DynamoDB (single table)
        local:            local_server.py / sam local        same handler code           LocalStack (or JSON file fallback)
```
- **Lambda** (`backend/src/app.py`): router, JWT auth, CORS, error handling. Business logic in `service.py`, pure algorithm in `assignment.py`.
- **DynamoDB single table** (`pk`/`sk`): `USER#`, `EMAIL#` (unique-email conditional write), `CODE#` (invite codes), `EVENT#id` with `META`, `MEMBER#`, `RESTRICT#`, `ASSIGN#`, `WISH#`. Per-user event index via `USER#id / EVENT#id`.
- **SAM** (`template.yaml`): table, HTTP API with throttling, function with least-privilege `DynamoDBCrudPolicy`, `NoEcho` JWT secret parameter.
- **LocalStack** (`docker-compose.yml`): DynamoDB emulation; same boto3 code path as AWS via `DYNAMODB_ENDPOINT`.

## Assignment engine
Randomised backtracking (most-constrained-first). Hard rules: everyone gives and receives exactly once, no self, no restricted pairs (both directions). Soft rule: avoid A->B/B->A, relaxed only if impossible. Every result is validated before it is saved.
**Late dropout:** keep every assignment whose giver and recipient remain; re-solve only the broken ones, releasing the fewest extra assignments needed. If no valid result exists, nothing is changed and the organizer is told why.

## Features
Auth and profile · events with budget, date, invite code, status (open, drawn, completed) · join/withdraw/remove · restrictions · private wishlists (add/edit/delete, optional links) · private reveal · dropout reassignment · dashboard.

## Demo sequence (about 4 minutes)
1. Log in as **alice** (organizer), create an event ("Family Christmas", $30). Or use the seeded Office event.
2. Copy the invite code; in private windows, sign up / log in as others and **join with the code**.
3. As Alice, add a **restriction** (e.g. Alice and Bob).
4. Participants add **wishlist** ideas (one with a link).
5. Alice presses **Draw names**; show that the event page and dashboard never list assignments.
6. Each user opens **Reveal my recipient** and sees only their recipient plus that person's wishlist.
7. A participant presses **Withdraw** (or Alice removes one): the toast shows how many assignments were preserved vs changed; reveal again to show the new valid match.
8. Alice marks the event **completed**.
Mention: 51 automated backend tests (the full API suite also runs on the DynamoDB store); LocalStack vs real AWS distinction (see README, "Verification status").
