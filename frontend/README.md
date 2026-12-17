# Frontend

The Next.js frontend is implemented with document management and grounded
question answering. The implementation specification is in
[docs/frontend.md](../docs/frontend.md).

## Run locally

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. The application expects the backend proxy at
`/api/backend`; copy `.env.example` to `.env.local` for direct local settings.

## Run Docker Compose

From the repository root:

```powershell
docker compose up --build -d
```

Open `http://localhost:3000`.

## Test

```powershell
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```
