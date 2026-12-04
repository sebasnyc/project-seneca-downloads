export const metadata = { title: 'Privacy policy' };

export default function Privacy() {
  return <article className="narrow">
    <h1>Privacy policy</h1>
    <h2>On your device</h2>
    <p>Seneca keeps your study workspace, including notes, chats and quizzes, on your device. If you connect a tutor or other service, Seneca shows what will be sent before making that request.</p>
    <h2>When you create an account</h2>
    <p>Supabase handles authentication and stores your profile, device registrations and synced text size. If you choose Google sign-in, Google handles identity verification. Vercel hosts this website. Downloads are served by GitHub.</p>
    <h2>Your choices</h2>
    <p>You can use the desktop app without an account. Your account page lets you change your password, end cloud sessions, export your cloud data as JSON, and request permanent deletion. Connected devices learn about session changes when they reconnect.</p>
    <h2>Retention and deletion</h2>
    <p>Cloud records, including deleted-setting markers needed for offline sync, are kept for the life of your account. Account deletion removes active cloud records and owned storage. It does not remove copies from your devices. Any infrastructure backups expire under the hosting configuration.</p>
  </article>;
}
