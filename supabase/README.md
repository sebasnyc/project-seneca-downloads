# Seneca cloud setup

## Supabase

1. Select a dedicated Supabase project and apply the SQL in `migrations/` using the linked Supabase CLI. Use a disposable project for the integration test.
2. Enable email/password with email confirmation, configure SMTP for public signups, and enable Google in Supabase Auth. Register the project's `/auth/v1/callback` endpoint with Google. Set the Auth Site URL to the deployed Seneca web origin and allowlist its exact `/auth/callback` URL.
3. Enable the Supabase OAuth 2.1 server. Set the authorization path to `/oauth/consent`. Register a public client named **Seneca Desktop** with the exact redirect URI `seneca-study://auth/callback`, grant types `authorization_code` and `refresh_token`, and token endpoint authentication method `none`. Copy the client ID to the website and desktop configuration.
4. The first release creates no application buckets and exposes no uploads. Before adding storage, assign every object its authenticated owner's UUID, add private bucket policies, and verify deletion with real objects. Confirm backup and audit retention for the production project before publishing the privacy policy.

## Vercel and desktop builds

Set the Vercel project root to `web` and framework to Next.js. Configure the environment names in [web/.env.example](../web/.env.example) using Vercel's environment settings. Set `SENECA_SITE_URL` to the canonical HTTPS origin. Keep `SUPABASE_SERVICE_ROLE_KEY` and `CRON_SECRET` in Vercel's server environment. The daily Vercel Cron job retries account deletions that were interrupted or had too many objects for an immediate response.

For desktop, set the four public configuration variables in the [root example](../.env.example). Source runs read them from the process environment. Windows and macOS packaging workflows read them from GitHub repository variables. Packaged builds require an `sb_publishable_` key when cloud configuration is supplied. Windows setup and the macOS bundle register the native callback. A source run or portable Windows binary requires its own OS protocol registration for browser handoff.

## Verify

Run `python supabase/tests/isolation.py` from the repository root with `SENECA_SUPABASE_URL`, `SENECA_SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_SERVICE_ROLE_KEY` set for a disposable project. Set `SENECA_OAUTH_CLIENT_ID` to include the PKCE exchange, refresh and native revocation checks. The test creates two users, verifies owner isolation, and syncs a setting through two independent SQLite databases, including an offline restart and a lost HTTP response. It also tests revocation, deletion fencing and the Auth cascade. Run the packaged desktop acceptance with the OS keychain and actual browser handoff before releasing.

For local web development, supply the web environment variables through the shell and run `npm ci` and `npm run dev` in `web/`. Run `npm run build` there for a production build.
