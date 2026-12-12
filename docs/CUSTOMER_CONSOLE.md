# Customer console · Phase 4

Use the Next.js App Router for the customer session. Its developer page already used same-origin cookies, CSRF, workspace membership and key scopes. Preserve those contracts and reuse the governance finding renderer. Vite depends on a separate bearer token, so its source remains available for standalone use. The deployed /app and /developer bookmarks redirect into /console. Public marketing and the recorded demo remain separate. No server-rendered page embeds tenant data.

The layout retains navigation and theme across pages. Switching workspaces reloads the document with only a workspace ID in tab storage. Every data read rechecks membership. Sign-out clears selection. Requests use no-store and errors never substitute simulated data.
