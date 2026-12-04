"""Publish a stable release from a successful "Seneca desktop packages" run.

Run from a clone of project-seneca-downloads, signed in with gh:
    python publish_from_run.py 0.16.0 <run_id> <commit>
Downloads the run's artifacts, verifies versions, commits and checksums the same way
publish_download.py and publish_macos.py do, then publishes the release as Latest.
"""
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = 'sebasnyc/project-seneca-downloads'
SOURCE = os.environ.get('SENECA_SOURCE_REPO', 'sebasnyc/project-seneca-prototype')
WORKFLOW = 'Seneca desktop packages'
MAX_BYTES = 512 * 1024 * 1024


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def request():
    version, run, commit = sys.argv[1:4]
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Stable versions only.')
    if not run.isdigit() or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Invalid run id or commit.')
    return version, run, commit


def windows(root, version, commit):
    setup = f'Seneca-{version}-Windows-x64-Setup.exe'
    names = [f'installer/output/{setup}', f'dist/Seneca-{version}-Windows-x64-Portable.zip',
             'dist/SHA256SUMS.txt', 'dist/build-info.json']
    compact = root / f'dist/Seneca-{version}-Windows-x64-Portable.7z'
    found = {str(p.relative_to(root)).replace('\\', '/') for p in root.rglob('*') if p.is_file()}
    expected = set(names) | ({str(compact.relative_to(root))} if compact.exists() else set())
    if found != expected:
        raise ValueError(f'Unexpected Windows release files: {sorted(found ^ expected)}')
    paths = [root / n for n in names] + ([compact] if compact.exists() else [])
    info = json.loads((root / 'dist/build-info.json').read_text(encoding='utf-8-sig'))
    if info['version'] != version or info['commit'] != commit:
        raise ValueError('Windows build version or commit does not match.')
    checks = {}
    for line in (root / 'dist/SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
        digest, name = line.split()
        checks[name] = digest
    binaries = [p for p in paths if p.suffix in ('.exe', '.zip', '.7z')]
    if set(checks) != {p.name for p in binaries}:
        raise ValueError('Unexpected checksum entries.')
    for p in binaries:
        if p.stat().st_size > MAX_BYTES or sha(p) != checks[p.name]:
            raise ValueError(f'Checksum or size failure: {p.name}')
    return paths


def mac(root, version, commit, arch):
    name = f'Seneca-{version}-macOS-{arch}.zip'
    path = root / name
    if [p.name for p in root.iterdir()] != [name] or path.stat().st_size > MAX_BYTES:
        raise ValueError(f'Unexpected Mac {arch} artifact.')
    with zipfile.ZipFile(path) as z:
        assert all(not n.startswith('/') and '..' not in Path(n).parts and '\\' not in n for n in z.namelist())
        info = json.loads(z.read('build-info.json'))
        assert info['version'] == version and info['architecture'] == arch and info['platform'] == 'macOS'
        assert info['commit'] == commit
        assert info['bundle_id'] == 'org.senecaproject.Seneca' and not info['notarized'] and not info['developer_id_signed']
        for n in ('LICENSE.md', 'NOTICE.txt'):
            assert z.read(n) == Path(n).read_bytes(), n
        bundle = plistlib.loads(z.read('Seneca.app/Contents/Info.plist'))
        assert bundle['CFBundleIdentifier'] == info['bundle_id'] and bundle['CFBundleShortVersionString'] == version
        assert info['minimum_macos'] == bundle['LSMinimumSystemVersion']
    out = root.parent / f'mac-{arch}-meta'
    out.mkdir()
    checksum = out / f'SHA256SUMS-macOS-{arch}.txt'
    checksum.write_text(f'{sha(path)}  {name}\n')
    provenance = out / f'build-info-macOS-{arch}.json'
    provenance.write_text(json.dumps(info, indent=2) + '\n')
    return [path, checksum, provenance]


def main():
    os.environ['GH_REPO'] = REPO
    version, run, commit = request()
    tag = 'v' + version
    meta = json.loads(gh('api', f'repos/{SOURCE}/actions/runs/{run}'))
    if meta['name'] != WORKFLOW or meta['conclusion'] != 'success' or meta['head_sha'] != commit:
        raise ValueError('Source run is not a successful package build of the expected commit.')
    existing = next((r for r in json.loads(gh('api', f'repos/{REPO}/releases?per_page=30')) if r['tag_name'] == tag), None)
    if existing and (not existing['draft'] or existing['assets']):
        raise ValueError('This version already has a published release or uploaded assets.')
    notes = Path('release-notes') / f'{version}.md'
    if not notes.is_file():
        raise ValueError('Missing release notes.')
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        paths = []
        for bundle in ('Seneca-Windows-x64', 'Seneca-macOS-arm64', 'Seneca-macOS-x86_64'):
            gh('run', 'download', run, '--repo', SOURCE, '--name', bundle, '--dir', str(tmp / bundle))
        paths += windows(tmp / 'Seneca-Windows-x64', version, commit)
        paths += mac(tmp / 'Seneca-macOS-arm64', version, commit, 'arm64')
        paths += mac(tmp / 'Seneca-macOS-x86_64', version, commit, 'x86_64')
        if len({p.name for p in paths}) != len(paths):
            raise ValueError('Duplicate asset names.')
        if existing:
            gh('release', 'edit', tag, '--title', f'Seneca {version}', '--notes-file', str(notes))
        else:
            gh('release', 'create', tag, '--draft', '--title', f'Seneca {version}', '--notes-file', str(notes), '--target', 'main')
        gh('release', 'upload', tag, *(str(p) for p in paths))
        release = next(r for r in json.loads(gh('api', f'repos/{REPO}/releases?per_page=20')) if r['tag_name'] == tag)
        assets = {a['name']: a for a in release['assets']}
        for p in paths:
            a = assets[p.name]
            if a['size'] != p.stat().st_size or a.get('digest') != 'sha256:' + sha(p):
                raise ValueError(f'Uploaded asset mismatch: {p.name}')
        gh('release', 'edit', tag, '--draft=false', '--prerelease=false', '--latest')
        print(f'https://github.com/{REPO}/releases/tag/{tag}')


if __name__ == '__main__':
    main()
