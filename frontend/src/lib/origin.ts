/**
 * Server-side addresses of the API and of the public site.
 *
 * Explicit settings win (API_ORIGIN, PUBLIC_BASE_URL: docker compose, a VPS). On Vercel the API is a service of
 * the same deployment, reached through the production domain that Vercel provides as
 * VERCEL_PROJECT_PRODUCTION_URL (a host name without scheme). Locally the defaults point at the dev servers.
 */
type Env = Record<string, string | undefined>;

function vercelProduction(env: Env): string | null {
  const host = env.VERCEL_PROJECT_PRODUCTION_URL;
  return host ? `https://${host}` : null;
}

export function apiOrigin(env: Env = process.env): string {
  return env.API_ORIGIN ?? vercelProduction(env) ?? "http://127.0.0.1:8000";
}

export function publicBaseUrl(env: Env = process.env): string {
  return env.PUBLIC_BASE_URL ?? vercelProduction(env) ?? "http://localhost:3000";
}
