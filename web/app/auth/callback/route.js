import { NextResponse } from 'next/server';
import { auth, nextPath } from '../../../lib/auth';

export async function GET(request) {
  const query = request.nextUrl.searchParams;
  const client = await auth({ writable: true });
  if (client && query.has('code')) {
    const { error } = await client.auth.exchangeCodeForSession(query.get('code'));
    if (!error) return NextResponse.redirect(new URL(nextPath(query.get('next')), request.url));
  }
  return NextResponse.redirect(new URL('/login?status=failed', request.url));
}
