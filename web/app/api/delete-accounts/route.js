import { timingSafeEqual } from 'node:crypto';
import { runDeletionQueue } from '../../../lib/deletion';

export const maxDuration = 60;

export async function GET(request) {
  const secret = process.env.CRON_SECRET;
  const actual = Buffer.from(request.headers.get('authorization') ?? '');
  const expected = Buffer.from('Bearer ' + secret);
  if (!secret || actual.length !== expected.length || !timingSafeEqual(actual, expected)) {
    return new Response(null, { status: 401 });
  }
  return Response.json({ pending: await runDeletionQueue() });
}
