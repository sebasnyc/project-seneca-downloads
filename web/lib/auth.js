import 'server-only';
import { createServerClient } from '@supabase/ssr';
import { cookies } from 'next/headers';

export async function auth({ writable = false } = {}) {
  const url = process.env.SENECA_SUPABASE_URL;
  const key = process.env.SENECA_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key) return null;
  const jar = await cookies();
  return createServerClient(url, key, {
    cookieOptions: { httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'lax' },
    cookies: {
      getAll: () => jar.getAll(),
      setAll(values) {
        if (!writable) return;
        for (const { name, value, options } of values) jar.set(name, value, options);
      },
    },
    global: { fetch: (input, init) => fetch(input, { ...init, cache: 'no-store' }) },
  });
}

export function nextPath(value) {
  if (value === '/account') return value;
  if (typeof value === 'string' && /^\/oauth\/consent\?authorization_id=[a-zA-Z0-9_-]{1,128}$/.test(value)) return value;
  return '/account';
}
