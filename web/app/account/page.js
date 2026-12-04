import { redirect } from 'next/navigation';
import { accountAction } from '../actions';
import { auth } from '../../lib/auth';

export const metadata = { title: 'Account' };
const messages = {
  reauth: 'Sign in again to confirm your identity, then retry this action.',
  'password-failed': 'Your password could not be updated. Try a stronger password or sign in again.',
  'password-saved': 'Password updated.',
  'delete-unavailable': 'Account deletion is unavailable or the confirmation did not match.',
};

export default async function Account({ searchParams }) {
  const params = await searchParams;
  const client = await auth();
  if (!client) redirect('/login?status=unavailable');
  const { data: { user } } = await client.auth.getUser();
  if (!user) redirect('/login');
  return <section className="narrow">
    <h1>Your account</h1>
    <p>{user.email}</p>
    {messages[params.status] && <p role="status">{messages[params.status]}</p>}
    <form action={accountAction} className="panel">
      <h2>Password</h2>
      <label>New password<input type="password" name="password" required minLength={8} autoComplete="new-password" /></label>
      <button name="action" value="password">Update password</button>
      <button formNoValidate name="action" value="reauth">Sign in again</button>
    </form>
    <div className="panel"><h2>Sessions and data</h2>
      <form action={accountAction}><button name="action" value="logout">Sign out all devices</button></form>
      <p>Cloud export includes your profile, registered devices and synced settings.</p>
      <a className="button" href="/account/export">Download JSON export</a>
    </div>
    <form action={accountAction} className="panel">
      <h2>Delete your account</h2>
      <p>This permanently deletes your cloud account and its data. Your desktop’s local study files stay on that device.</p>
      <label>Type DELETE to confirm<input name="confirmation" required pattern="DELETE" autoComplete="off" /></label>
      <button className="danger" name="action" value="delete">Delete account</button>
    </form>
  </section>;
}
