"""Render the GitHub release download table from uploaded asset metadata."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from app_version import APP_VERSION
from release_assets import release_distribution

BEGIN = '<!-- clickntranslate-downloads:start -->'
END = '<!-- clickntranslate-downloads:end -->'
PLATFORMS = ('Windows', 'macOS', 'Linux', 'Android')
FORMATS = ('Setup', 'Portable ZIP', 'MSIX', 'DMG', 'App ZIP', 'AppImage', 'tar.gz', 'APK')

SYSTEM_LABELS = {'Windows': 'Windows 10/11', 'macOS': 'macOS 13.4+', 'Android': 'Android 8+'}
FORMAT_LABELS = {'Setup': 'Installer', 'App ZIP': 'ZIP'}


def package(name, tag=None):
    variant = release_distribution(name, tag)
    if variant and variant[0] == 'macOS':
        platform, kind, arch = variant
        return platform, kind, {'ARM64': 'Apple Silicon', 'x64': 'Intel'}.get(arch, arch)
    return variant


def render_table(repository, tag, assets):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', repository, flags=re.ASCII):
        raise ValueError('Expected a GitHub repository in owner/name form')
    base_url = f'https://github.com/{repository}/releases/download/{quote(tag, safe="")}/'
    rows = []
    has_manifest = False
    for asset in assets:
        if asset.get('state') != 'uploaded' or asset['size'] <= 0:
            continue
        name = asset['name']
        if name == 'SHA256SUMS.txt':
            has_manifest = True
        variant = package(name, tag)
        if variant:
            rows.append((*variant, asset))

    if not rows:
        return 'No application packages are attached to this release.'
    rows.sort(key=lambda row: (PLATFORMS.index(row[0]), row[2] != 'Universal', row[2],
                               FORMATS.index(row[1]), row[3]['name']))
    # Some older releases also contained a secondary network installer for the updater.
    installers = {arch for platform, kind, arch, asset in rows if platform == 'Windows' and kind == 'Setup'
                  and '-windows-' in asset['name'].lower()}
    groups = {}
    checksums = []
    for platform, kind, arch, asset in rows:
        name = asset['name']
        if arch in installers and name.lower().startswith('clickntranslate-setup-'):
            continue
        size = asset['size']
        amount = f'{size / 1_000_000:.0f} MB' if size >= 1_000_000 else f'{(size + 999) // 1000} kB'
        label = FORMAT_LABELS.get(kind, kind)
        link = f'[{label} · {amount}]({base_url}{quote(name, safe="")})'
        groups.setdefault((platform, arch), []).append(link)
        if not has_manifest and re.fullmatch(r'sha256:[0-9a-fA-F]{64}', asset.get('digest') or ''):
            checksums.append(f"- `{name}` · `{asset['digest'][7:]}`")

    lines = ['| System | Download | Other format |', '| --- | --- | --- |']
    for (platform, arch), links in groups.items():
        system = SYSTEM_LABELS.get(platform, platform) if tag.removeprefix('v') == APP_VERSION else platform
        if arch:
            system += f' · {arch}'
        alternatives = ' · '.join(links[1:]) or '—'
        lines.append(f'| {system} | {links[0]} | {alternatives} |')

    if has_manifest:
        lines.extend(['', f'[SHA-256 checksums]({base_url}SHA256SUMS.txt)'])
    elif checksums:
        lines.extend(['', '<details>', '<summary>SHA-256 checksums</summary>', '', *checksums, '', '</details>'])
    return '\n'.join(lines)


def with_table(body, table):
    block = f'{BEGIN}\n{table}\n{END}'
    if BEGIN not in body and END not in body:
        return block + ('\n\n' + body if body else '')
    before, _, rest = body.partition(BEGIN)
    if body.count(BEGIN) != 1 or body.count(END) != 1 or END not in rest:
        raise ValueError('Ambiguous download table markers in release notes')
    return before + block + rest.partition(END)[2]


def github_api(*args, payload=None):
    content = json.dumps(payload).encode() if payload is not None else None
    output = subprocess.check_output(['gh', 'api', *args], input=content)
    return json.loads(output)


def refresh_release(repository, release_id, draft, api=github_api):
    if release_id < 1:
        raise ValueError('Invalid GitHub release ID')
    endpoint = f'repos/{repository}/releases/{release_id}'
    release = api(endpoint)
    if release['draft'] is not draft:
        raise ValueError('Release state changed. Refresh the intended release.')
    pages = api('--paginate', '--slurp', endpoint + '/assets?per_page=100')
    table = render_table(repository, release['tag_name'], (asset for page in pages for asset in page))
    # Preserve edits made while listing the assets.
    current = api(endpoint)
    if current['draft'] is not draft or current['tag_name'] != release['tag_name']:
        raise ValueError('Release state or tag changed while preparing the notes')
    body = with_table(current.get('body') or '', table)
    if body != current.get('body'):
        payload = {'body': body}
        if draft:
            # GitHub can reset a draft's pending tag to an untagged-* name on edit.
            payload['tag_name'] = current['tag_name']
        api('--method', 'PATCH', endpoint, '--input', '-', payload=payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', required=True, help='GitHub owner/repository')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--preview-json', type=Path, help='Render a saved GitHub release to stdout')
    source.add_argument('--refresh-draft', type=int, metavar='ID', help='Update the notes of this existing draft')
    source.add_argument('--refresh-published', type=int, metavar='ID', help='Update these published notes')
    args = parser.parse_args()
    if args.preview_json:
        release = json.loads(args.preview_json.read_text(encoding='utf-8-sig'))
        table = render_table(args.repository, release['tag_name'], release['assets'])
        print(with_table(release.get('body') or '', table))
        return
    refresh_release(args.repository, args.refresh_draft if args.refresh_draft is not None else args.refresh_published,
                    draft=args.refresh_draft is not None)


if __name__ == '__main__':
    main()
