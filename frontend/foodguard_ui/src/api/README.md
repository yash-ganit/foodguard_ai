# API adapter

`foodSafeApi` is the single frontend-facing service facade. Components should call its methods and should not contain direct `fetch()` calls.

- `VITE_DATA_MODE=mock` (default): calls `mockApi.js`; no backend required.
- `VITE_DATA_MODE=api`: calls the FastAPI routes in `foodSafeApi.js` using `VITE_API_BASE_URL`.
- `.env.example` shows the local defaults. Copy it to `.env` for local configuration.

Example:

```js
import { foodSafeApi } from "./api/foodSafeApi";

const rows = await foodSafeApi.searchEstablishments("Harbor");
```

The current screens still contain their original local demo state in `frontend/foodguard_ui/src/main.jsx`; this adapter is the integration seam for the next wiring pass. Do not assume switching `VITE_DATA_MODE` alone connects every existing screen yet. Wire each screen/action to the matching facade method as the backend contract is implemented.
