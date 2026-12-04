'use server';

import { redirect } from 'next/navigation';
import { auth, nextPath } from '../lib/auth';
import { processDeletion } from '../lib/deletion';

export async function login(form) {
  const client = await auth({ writable: true });
  const next = nextPath(form.get('next'));
  const back = '/login?' + new URLSearchParams({ next });
  if (!client || !process.env.SENECA_SITE_URL) redirect(back + '&status=unavailable');
  const callback = new URL('/auth/callback', process.env.SENECA_SITE_URL);
  callback.searchParams.set('next', next);
  const email = String(form.get('email') ?? '').trim();
  const password = String(form.get('password') ?? '');
  switch (form.get('action')) {
    case 'google': {
      const { data, error } = await client.auth.signInWithOAuth({
        provider: 'google', options: { redirectTo: callback.href, queryParams: { prompt: 'select_account' } },
      });
      if (!error && data.url) redirect(data.url);
      break;
    }
    case 'signup': {
      const { data, error } = await client.auth.signUp({
        email, password, options: { emailRedirectTo: callback.href },
      });
      if (!error) redirect(data.session ? next : back + '&status=confirm');
      break;
    }
    case 'recover': {
      const { error } = await client.auth.resetPasswordForEmail(email, { redirectTo: callback.href });
      if (!error) redirect(back + '&status=confirm');
      break;
    }
    case 'signin': {
      const { error } = await client.auth.signInWithPassword({ email, password });
      if (!error) redirect(next);
      break;
    }
  }
  redirect(back + '&status=failed');
}

export async function accountAction(form) {
  const client = await auth({ writable: true });
  if (!client) redirect('/login?status=unavailable');
  const { data: { user } } = await client.auth.getUser();
  if (!user) redirect('/login');
  const action = form.get('action');
  if (action === 'reauth') {
    await client.auth.signOut({ scope: 'local' });
    redirect('/login?next=%2Faccount');
  }
  if (action === 'delete' && (!process.env.SUPABASE_SERVICE_ROLE_KEY || form.get('confirmation') !== 'DELETE')) {
    redirect('/account?status=delete-unavailable');
  }
  if (!['password', 'delete', 'logout'].includes(action)) redirect('/account');
  const { error } = await client.rpc('seneca_account', { action });
  if (error) redirect('/account?status=reauth');
  if (action === 'password') {
    const password = String(form.get('password') ?? '');
    const { error: updateError } = await client.auth.updateUser({ password });
    redirect('/account?status=' + (updateError ? 'password-failed' : 'password-saved'));
  }
  await client.auth.signOut({ scope: 'local' });
  if (action === 'delete') {
    let done = false;
    try {
      done = await processDeletion(user.id);
    } catch {
      // The durable deletion queue is retried by the scheduled worker.
    }
    redirect('/login?status=' + (done ? 'deleted' : 'deleting'));
  }
  redirect('/login?status=signed-out');
}
