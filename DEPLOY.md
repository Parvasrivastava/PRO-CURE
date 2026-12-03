# Putting PRO-cure online for a few days (Render + Vercel)

Do not upload real documents: this is a prototype, and with a Gemini key PDFs are sent to Google.

## 1. Backend on Render
1. Sign in at https://dashboard.render.com with GitHub.
2. **New > Blueprint**, pick the `PRO-CURE` repository. Render reads `render.yaml`.
3. Enter the two private values it asks for:
   - `SEED_ADMIN_PASSWORD`: a new password, 10+ characters.
   - `GEMINI_API_KEY`: your key, or leave empty for offline mock mode.
4. Deploy, then copy the service URL (like `https://pro-cure-api.onrender.com`).
   Opening it should show `{"status":"ok",...}`.

## 2. Website on Vercel
1. Sign in at https://vercel.com with GitHub.
2. **Add New > Project**, import `PRO-CURE`.
3. Set **Root Directory** to `frontend`.
4. Add two environment variables:
   - `BACKEND_URL` = the Render URL, with no slash at the end.
   - `NEXT_PUBLIC_PUBLIC_DEMO` = `1`
5. Deploy and open the Vercel link.

## Who can sign in
The login page is already filled in with the officer account: judges only press **Login**.

| Who | Account | Password |
|---|---|---|
| Judges (full officer features) | officer@cpcl.demo (pre-filled) | Officer@123 (pre-filled) |
| Judges (read-only / agency isolation) | auditor@cpcl.demo, officer@nr.demo | one click on the login page |
| You only | admin@procure.demo | your `SEED_ADMIN_PASSWORD` |

Anyone who finds the link can sign in as an officer. With `PUBLIC_DEPLOY=1` these shared accounts cannot
be changed or locked, and the published portal ingest keys do not work.

## Limits of the free plans
- The backend sleeps after 15 minutes without traffic and takes about a minute to wake. Open the site before a demo.
- Uploads, new bids and verdicts disappear when the backend sleeps or restarts; the demo data returns.
- Someone could lock the admin account for 15 minutes with wrong passwords.

## Undeploy
- Render: open the service > **Settings** > **Delete Web Service** (also delete the Blueprint).
- Vercel: open the project > **Settings** > **Delete Project**.
- Afterwards, you can revoke the Gemini key in Google AI Studio and create a new one.
