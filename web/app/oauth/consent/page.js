import { redirect } from 'next/navigation';
import { auth } from '../../../lib/auth';

export const metadata = { title: 'Connect desktop' };

function desktopLink(value) {
  if (typeof value !== 'string') return null;
  const url = new URL(value);
  return url.protocol === 'seneca-study:' && url.host === 'auth' && url.pathname === '/callback'
    && !url.username && !url.password && !url.hash ? url.href : null;
}

async function approve(form) {
  'use server';
  const client = await auth({ writable: true });
  const id = String(form.get('id') ?? '');
  const info = await client?.auth.oauth.getAuthorizationDetails(id);
  if (!info?.data || (info.data.client?.id !== process.env.SENECA_OAUTH_CLIENT_ID && !info.data.redirect_url)) {
    redirect('/oauth/consent');
  }
  const result = info.data.redirect_url ? info : await client.auth.oauth.approveAuthorization(id);
  const url = desktopLink(result.data?.redirect_url);
  if (url) redirect(url);
  redirect('/oauth/consent');
}

export default async function Consent({ searchParams }) {
  const { authorization_id: id } = await searchParams;
  const client = await auth();
  if (!client || typeof id !== 'string' || !/^[a-zA-Z0-9_-]{1,128}$/.test(id)) {
    return <section className="panel narrow"><h1>Open Seneca to sign in</h1><p>Start again from Account in desktop settings.</p></section>;
  }
  const { data: { user } } = await client.auth.getUser();
  if (!user) redirect('/login?' + new URLSearchParams({ next: '/oauth/consent?authorization_id=' + id }));
  const { data } = await client.auth.oauth.getAuthorizationDetails(id);
  const url = desktopLink(data?.redirect_url);
  const allowed = data?.client?.id === process.env.SENECA_OAUTH_CLIENT_ID;
  return <section className="panel narrow"><h1>Connect Seneca Desktop</h1>
    <p>Signed in as {user.email}.</p>
    {url ? <a className="button primary" href={url}>Open Seneca</a> : allowed
      ? <form action={approve}><input type="hidden" name="id" value={id} /><button className="primary">Allow and open Seneca</button></form>
      : <p>Open Seneca and start a new sign-in request.</p>}
  </section>;
}
