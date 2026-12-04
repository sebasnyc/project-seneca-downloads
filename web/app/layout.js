import Link from 'next/link';
import './style.css';

export const metadata = {
  title: { default: 'Seneca', template: '%s · Seneca' },
  description: 'A desktop study companion for your own pace.',
};

export default function Layout({ children }) {
  return <html lang="en"><body>
    <a className="skip" href="#main">Skip to content</a>
    <header><nav aria-label="Main"><Link className="brand" href="/">Seneca</Link>
      <div><Link href="/download">Download</Link><Link href="/account">Account</Link></div>
    </nav></header>
    <main id="main">{children}</main>
    <footer><span>Seneca by Sebastian Canales</span><Link href="/privacy">Privacy policy</Link></footer>
  </body></html>;
}
