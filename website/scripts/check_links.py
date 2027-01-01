#!/usr/bin/env python3
"""Check every link in the built site (website/dist).

    python3 website/scripts/check_links.py                    # internal links, files and icons; no network
    python3 website/scripts/check_links.py --external OUT.json  # also request every external link

build.py runs the internal check on every build, so a page with a dead link or without a site icon
cannot be published. The external check needs the network and is never part of a build: sites change,
block automated requests or go down. It fails only when a page is confirmed missing (404 or 410 twice).
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime
import html
import html.parser
import http.client
import json
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / 'website/dist'
ORIGIN = 'https://site.invalid'
URL_ATTRIBUTES = {'href', 'src', 'srcset', 'action', 'formaction', 'poster', 'data', 'cite', 'xlink:href'}
CSS_URL = re.compile(r'url\(\s*["\']?([^"\')]+)')
# The source repository answers 404 to signed-out visitors. Chapter links must use this repository's public copy.
PRIVATE = re.compile(r'https?://(?:github\.com|raw\.githubusercontent\.com)/swarnsingh/android-staff-engineer-playbook(?=[/?#]|$)')
PUBLIC_COPY = 'https://github.com/swarnsingh/android-staff-engineer-playbook-website/blob/main/'
# Pages that robots get instead of the real one.
CHALLENGE = re.compile(r'not a bot|just a moment|attention required|are you a robot|access denied|verify you are human', re.I)

MISSING = {404, 410}
BLOCKED = {401, 402, 403, 405, 406, 407, 418, 429, 451, 999}
TIMEOUT, WORKERS, PER_HOST, BODY_LIMIT = 20, 24, 6, 4_000_000
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; link-check/1.0)', 'Accept': 'text/html,*/*;q=0.8', 'Accept-Language': 'en'}


class Page(html.parser.HTMLParser):
    """The link targets a page offers and every URL it refers to."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.icons, self.in_style = set(), [], set(), False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        values = {k: v or '' for k, v in attrs}
        self.in_style = tag == 'style'
        if values.get('id'):
            self.ids.add(values['id'])
        if tag == 'a' and values.get('name'):
            self.ids.add(values['name'])
        if tag == 'link' and {'icon', 'apple-touch-icon'} & set(values.get('rel', '').split()):
            self.icons.add(values.get('rel'))
        for name, value in values.items():
            if name == 'srcset':
                self.links += [(tag, part.split()[0]) for part in value.split(',') if part.strip()]
            elif name in URL_ATTRIBUTES:
                self.links.append((tag, value))
            elif name == 'style':
                self.links += [(tag, url) for url in CSS_URL.findall(value)]

    def handle_endtag(self, tag):
        self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.links += [('style', url) for url in CSS_URL.findall(data)]


class Site:
    def __init__(self, dist=DIST, base='/', root=ROOT):
        self.dist, self.base, self.root = Path(dist), base, Path(root)
        self.pages = {self.url(f): Page(f.read_text(encoding='utf-8')) for f in sorted(self.dist.rglob('*.html'))}
        catalog = self.dist / 'nav-data.js'
        text = catalog.read_text(encoding='utf-8') if catalog.exists() else '= []'
        self.catalog = json.loads(text.split('=', 1)[1].strip().rstrip(';'))

    def url(self, file):
        path = file.relative_to(self.dist).as_posix()
        return self.base + re.sub(r'(^|/)index\.html$', r'\1', path)

    def links(self):
        """(where, kind, absolute URL) for every reference in pages, style sheets and the topic list."""
        for url, page in self.pages.items():
            for tag, value in page.links:
                yield url, tag, urllib.parse.urljoin(ORIGIN + url, value.strip())
        for sheet in sorted(self.dist.rglob('*.css')):
            for value in CSS_URL.findall(sheet.read_text(encoding='utf-8')):
                yield self.url(sheet), 'css', urllib.parse.urljoin(ORIGIN + self.url(sheet), value.strip())
        for topic in self.catalog:
            for chapter in topic['chapters']:
                if chapter.get('rendered'):
                    yield 'topic list', 'a', ORIGIN + self.base + chapter['path'].removesuffix('.md') + '/'
                if chapter.get('source_url'):
                    yield 'topic list', 'a', chapter['source_url']

    def problem(self, url):
        """Why an internal URL does not work, or None."""
        parts = urllib.parse.urlsplit(url)
        path = urllib.parse.unquote(parts.path)
        if not path.startswith(self.base):
            return f'outside the site base {self.base}'
        file = self.dist / path[len(self.base):]
        if file.is_dir():
            if not path.endswith('/'):
                path += '/'
            file /= 'index.html'
        if not file.is_file():
            return 'no such page or file'
        fragment = urllib.parse.unquote(parts.fragment)
        if fragment and path in self.pages and fragment not in self.pages[path].ids:
            return 'the page has no such section'
        return None

    def check(self):
        """(counts, problems) for everything that can be checked without the network."""
        counts, problems, known = collections.Counter(), collections.defaultdict(set), {}
        for where, kind, url in self.links():
            parts = urllib.parse.urlsplit(url)
            if parts.scheme in ('http', 'https') and parts.netloc != urllib.parse.urlsplit(ORIGIN).netloc:
                counts['external'] += 1
                if PRIVATE.match(url):
                    problems[f'{url}: opens a private repository'].add(where)
                elif url.startswith(PUBLIC_COPY):
                    counts['public copies'] += 1
                    if not (self.root / urllib.parse.unquote(parts.path.split('/blob/main/', 1)[1])).is_file():
                        problems[f'{url}: this repository has no such file'].add(where)
                continue
            if parts.scheme not in ('http', 'https'):
                counts['other'] += 1
                if parts.scheme not in ('mailto', 'tel', 'data'):
                    problems[f'{url}: unexpected link type'].add(where)
                continue
            counts['in-page' if parts.fragment and ORIGIN + where == url.partition('#')[0] else 'internal'] += 1
            if url not in known:
                known[url] = self.problem(url)
            if known[url]:
                problems[f'{url.removeprefix(ORIGIN)}: {known[url]}'].add(where)
        for url, page in self.pages.items():
            if not {'icon', 'apple-touch-icon'} <= page.icons:
                problems['page without a site icon'].add(url)
        counts['pages'] = len(self.pages)
        return counts, {k: sorted(v) for k, v in sorted(problems.items())}

    def external(self):
        """{URL: pages that use it}."""
        found = collections.defaultdict(set)
        for where, _, url in self.links():
            if url.startswith(('http://', 'https://')) and not url.startswith(ORIGIN + '/'):
                found[url].add(where)
        return {url: sorted(pages) for url, pages in sorted(found.items())}


def lines(problems, limit=12):
    """Readable problem lines, each with the first pages it affects."""
    out = []
    for problem, pages in problems.items():
        more = f' and {len(pages) - 3} more' if len(pages) > 3 else ''
        out.append(f'{problem} (on {", ".join(pages[:3])}{more})')
    return out if limit is None else out[:limit] + ([f'… and {len(out) - limit} more'] if len(out) > limit else [])


def require(dist, base):
    """Fail the build when an internal link, file or icon is missing."""
    counts, problems = Site(dist, base).check()
    if problems:
        raise ValueError(f'{len(problems)} link problems in the built site:\n  ' + '\n  '.join(lines(problems)))
    print(f'Links: {counts["internal"]} internal, {counts["in-page"]} in-page and {counts["public copies"]} chapter-source links on {counts["pages"]} pages, 0 problems.')


# --- External links -------------------------------------------------------------------------------

def fetch(url, want_body):
    """(status, final URL, body) for one request, or (None, None, reason) when nothing answered."""
    request = urllib.request.Request(urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]"), headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(BODY_LIMIT) if want_body else response.read(65_536)
            return response.status, response.geturl(), body.decode('utf-8', 'replace')
    except urllib.error.HTTPError as error:
        return error.code, error.geturl(), ''
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError) as error:
        return None, None, str(getattr(error, 'reason', error))[:160]


def classify(status, asked, final, body, fragments=()):
    """(verdict, note) for an answer. Only a 404 or 410 is evidence that a page is gone."""
    if status is None:
        return 'unreachable', body
    if status in MISSING:
        return 'broken', f'HTTP {status}'
    if status in BLOCKED:
        return 'blocked', f'HTTP {status}'
    if status >= 400:
        return 'unreachable', f'HTTP {status}'
    title = re.search(r'<title[^>]*>(.*?)</title>', body, re.S | re.I)
    title = ' '.join(html.unescape(title.group(1)).split()) if title else ''
    if CHALLENGE.search(title):
        return 'blocked', f'robot check: "{title[:60]}"'
    if re.search(r'\b404\b|page (?:not found|doesn.t exist)|^not found', title, re.I):
        return 'suspect', f'answers 200 with the title "{title[:80]}"'
    before, after = urllib.parse.urlsplit(asked), urllib.parse.urlsplit(final or asked)
    if before.path.strip('/') and not after.path.strip('/') and not after.query:
        return 'suspect', f'redirects to the home page {final}'
    lost = [f for f in fragments if not has_anchor(body, f)]
    if lost:
        return 'anchor', 'page works; section not in its served HTML: ' + ', '.join('#' + f for f in lost)
    return 'ok', '' if final in (None, asked) else f'redirects to {final}'


def has_anchor(body, fragment):
    # Text fragments and GitHub line numbers are resolved by the browser, not by an id.
    if fragment.startswith(':~:') or re.fullmatch(r'L\d+(C\d+)?(-L\d+(C\d+)?)?', fragment):
        return True
    body, names = html.unescape(body), {fragment, urllib.parse.unquote(fragment)}
    return any(re.search(r'(?:id|name)\s*=\s*["\']?(?:user-content-)?' + re.escape(n) + r'(?=["\'\s>])', body) for n in names)


def check_external(found, workers=WORKERS, get=fetch, pause=1.5):
    """One result per page address; fragments are checked against that page's HTML."""
    targets = collections.defaultdict(lambda: {'fragments': set(), 'pages': set()})
    for url, pages in found.items():
        address, _, fragment = url.partition('#')
        targets[address]['pages'].update(pages)
        if fragment:
            targets[address]['fragments'].add(fragment)
    limits = collections.defaultdict(lambda: threading.Semaphore(PER_HOST))
    hosts = {address: limits[urllib.parse.urlsplit(address).netloc] for address in targets}

    def one(address):
        target = targets[address]
        row = {'url': address, 'fragments': sorted(target['fragments']), 'pages': sorted(target['pages'])}
        with hosts[address]:
            missing = 0
            for attempt in range(3):
                status, final, body = get(address, bool(target['fragments']))
                verdict, note = classify(status, address, final, body, row['fragments'])
                missing += verdict == 'broken'
                # Only two missing answers prove a page is gone, so one missing answer always gets every try.
                # Other bad answers are confirmed once more; rate limits and outages get a third chance.
                if verdict in ('ok', 'anchor', 'suspect') or missing == 2 or (attempt and not missing and status not in (429, None)):
                    break
                time.sleep(pause * (attempt + 1) * (4 if status == 429 else 1))
        if verdict == 'broken' and missing < 2:
            verdict, note = 'unreachable', note + ' once, after other failures; not confirmed'
        return row | {'verdict': verdict, 'status': status, 'note': note}

    # Interleave hosts so one slow site does not hold every worker.
    queues = collections.defaultdict(list)
    for address in sorted(targets):
        queues[urllib.parse.urlsplit(address).netloc].append(address)
    ordered = [q[i] for i in range(max(map(len, queues.values()), default=0)) for q in queues.values() if i < len(q)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return sorted(pool.map(one, ordered), key=lambda row: row['url'])


LABELS = {
    'ok': 'work', 'anchor': 'work, but the linked section is not in the served HTML', 'suspect': 'answer but look wrong',
    'broken': 'confirmed missing (404 or 410 twice)', 'blocked': 'refuse automated requests; not verified',
    'unreachable': 'did not answer usefully; not verified'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dist', type=Path, default=DIST)
    parser.add_argument('--base', help='site base path; read from a built page by default')
    parser.add_argument('--external', type=Path, metavar='OUT.json', help='request every external link and save the results')
    args = parser.parse_args(argv)
    base = args.base or re.search(r'data-base="([^"]*)"', (args.dist / 'kotlin/index.html').read_text())[1]
    site = Site(args.dist, base)
    counts, problems = site.check()
    print(f'Internal: {counts["internal"]} links and {counts["in-page"]} in-page links on {counts["pages"]} pages; {len(problems)} problems')
    for line in lines(problems, None):
        print('  ' + line)
    failed = bool(problems)
    if args.external:
        socket.setdefaulttimeout(TIMEOUT)
        found = site.external()
        results = check_external(found)
        totals = collections.Counter(row['verdict'] for row in results)
        date = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        args.external.parent.mkdir(parents=True, exist_ok=True)
        args.external.write_text(json.dumps({'checked_at': date, 'links': counts['external'], 'addresses': len(results),
                                             'totals': dict(totals), 'results': results}, indent=1, ensure_ascii=False) + '\n')
        print(f'External: {counts["external"]} links to {len(results)} addresses, as of {date}')
        for verdict, label in LABELS.items():
            print(f'  {totals[verdict]:5d} {label}')
        for row in results:
            if row['verdict'] in ('broken', 'suspect'):
                print(f'  {row["verdict"].upper()} {row["url"]}: {row["note"]} (on {", ".join(row["pages"][:3])})')
        failed |= totals['broken'] > 0
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
