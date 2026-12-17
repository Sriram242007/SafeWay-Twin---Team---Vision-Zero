# SafeWay Twin frontend

Road safety command centre for Tamil Nadu's rural road network: React 19, Vite, Tailwind CSS v4,
Leaflet, Recharts and React Router.

| Route | Page |
|---|---|
| `/` | Dashboard: network size, risk tiers, critical roads, surface and treatment mix |
| `/map` | Risk map: roads coloured by passport risk, filters by tier, district, category, school zones |
| `/passport/:erId` | Road Safety Passport: shape, speed fit, contributing risks, evidence, recommendation |
| `/drive` | Driver: live GPS or a deterministic simulated route, speed warnings, hazards ahead, voice alerts |
| `/inspect` | AI inspection: upload a road photo, see the model's detections and confidence |
| `/plan` | Intervention planner: passport recommendations and a budget optimiser |

## Run

Needs Node 20+ and the SafeWay Twin API on port 8000 (see `API.md` for what it must serve).

```powershell
npm install
npm run dev
```

Open http://localhost:5173. Requests to `/api` go to `http://127.0.0.1:8000` through Vite's proxy.
Without the API, every page loads and says the API is offline; nothing shows invented numbers.

## Scripts

| Command | Does |
|---|---|
| `npm run dev` | Dev server with hot reload |
| `npm run build` | Production build into `dist/` |
| `npm run preview` | Serve the build (also proxies `/api`) |
| `npm test` | Unit tests (Vitest) |
| `npm run lint` | Oxlint |

## Configuration

Copy `.env.example` to `.env.local` and change what you need. Never commit `.env*` files other than the example.

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Where the dev/preview proxy sends `/api` |
| `VITE_API_BASE_URL` | empty (same origin) | Call the API directly, e.g. a deployed backend |
| `VITE_MAP_TILE_URL` | OpenStreetMap standard tiles, darkened in CSS | A dark tile service of your own |
| `VITE_MAP_TILE_ATTRIBUTION` | OpenStreetMap credit | Attribution for that tile service |

OpenStreetMap's public tiles are fine for development and demos. Their usage policy rules out heavy
production traffic, so use your own tile provider before a public launch.

## Notes

- **GPS and voice** need a secure context: `localhost` or HTTPS. On a phone, serve over HTTPS.
- **Simulated route** walks the real road geometry with a waypoint every 25 m and a fixed speed profile,
  so every run sends the same readings to the API.
- **Design**: "Night Highway" - asphalt surfaces, road-paint whites, a hi-vis lime accent and Indian
  green guide-sign plates. Risk colours (blue, amber, orange, magenta) were checked for colour-blind
  separation, and each tier also has its own sign shape and map line weight.
