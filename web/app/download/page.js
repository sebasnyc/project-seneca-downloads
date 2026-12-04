const releases = 'https://github.com/sebasnyc/project-seneca-downloads/releases';
export const metadata = { title: 'Download' };

async function latest() {
  try {
    const response = await fetch('https://api.github.com/repos/sebasnyc/project-seneca-downloads/releases/latest', {
      headers: { Accept: 'application/vnd.github+json' },
      next: { revalidate: 300 },
      signal: AbortSignal.timeout(4500),
    });
    if (response.ok) return response.json();
  } catch {
    return null;
  }
  return null;
}

export default async function Download() {
  const release = await latest();
  const packages = (release?.assets ?? []).filter(({ name, browser_download_url }) =>
    /\.(exe|dmg|zip|7z|pkg)$/i.test(name) && browser_download_url.startsWith(releases + '/download/'));
  return <section className="narrow">
    <h1>Download Seneca</h1>
    {release && packages.length > 0 ? <>
      <p>Latest stable release <strong>{release.tag_name}</strong></p>
      <ul className="downloads">{packages.map(asset => <li key={asset.id}>
        <a href={asset.browser_download_url}>{asset.name}</a> <span>{Math.round(asset.size / 1048576)} MB</span>
      </li>)}</ul>
    </> : <p>Installer details are available on the releases page.</p>}
    <a className="button" href={releases}>View releases on GitHub</a>
  </section>;
}
