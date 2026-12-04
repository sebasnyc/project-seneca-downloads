import { auth } from '../../../lib/auth';

export async function GET() {
  const client = await auth({ writable: true });
  if (!client) return new Response('Account access is unavailable.', { status: 503 });
  const { data, error } = await client.rpc('seneca_account', { action: 'export' });
  if (error) return new Response('Sign in again to download your export.', { status: 403 });
  return new Response(JSON.stringify(data, null, 2), {
    headers: {
      'Content-Type': 'application/json',
      'Content-Disposition': 'attachment; filename="seneca-cloud-export.json"',
      'Cache-Control': 'private, no-store',
    },
  });
}
