#!/usr/bin/env python3
"""Check that each internal link leads where its label says, not only to something that exists.

    python3 website/scripts/check_destinations.py              # compare the built site with the reviewed mapping
    python3 website/scripts/check_destinations.py --list       # also list every link that waits for a person
    python3 website/scripts/check_destinations.py --plan FILE  # also write the clicks for check_destinations.mjs

check_links.py proves that a target exists. An ANR link that opens the Compose Stability chapter passes it.
This check works out the expected destination from the page, the link's place on it and its label, using
website/content/link-destinations.json. It never uses the link's own address to decide what to expect.

  wrong      the mapping names another page or section: the build fails
  review     a person must decide whether the label fits; the link must still lead where the entry says
  unreviewed no rule or entry covers the label: counted and listed, never guessed
"""
from __future__ import annotations

import argparse
import collections
import html.parser
import json
import posixpath
import re
import sys
import urllib.parse
from pathlib import Path
from typing import NamedTuple, Optional

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / 'website/dist'
MAPPING = ROOT / 'website/content/link-destinations.json'
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
# Where a link stands, by the class of the link or of an element around it. Anything else is 'text'.
PLACES = (('skip', 'skip'), ('brand', 'brand'), ('breadcrumbs', 'breadcrumb'), ('chapter-navigation', 'previous or next'),
          ('path-phase-grid', 'phase card'), ('path-actions', 'start button'), ('mobile-outline', 'phone outline'),
          ('page-outline', 'outline'), ('wt-steps', 'step bar'), ('wt-progress', 'step bar'), ('lesson-footer', 'footer'))
# Links whose text is a heading of their own page. Scripts drop some when a section moves to another tab, and
# check_navigation.mjs clicks those that remain, so these are compared in the built page only.
OWN_PAGE = ('skip', 'outline', 'phone outline')
CARD = re.compile(r'Phase (\d+) ?(.+?) ?(\d+) chapters? · (View sequence|Start this phase) →')
STEP = re.compile(r'(\d+) ?(.+?) ?(?:~[\d–-]+ min|No time hint)')
FILE_NAME = re.compile(r'([\w./-]+)\.md')
ANR = 'android/performance/anrs'


class Target(NamedTuple):
    """A page, and the heading text of a section on it or '#id' for a place without its own heading."""
    page: str
    section: Optional[str] = None

    def __str__(self):
        return (self.page or 'home page') + (f' # {self.section}' if self.section else '')


def target(text):
    page, _, section = text.partition(' # ')
    return Target(page.strip(), section.strip() or None)


def squash(text):
    return ' '.join(text.split())


def words(text):
    """Letters and digits only, so 'Threads & Looper' and 'threads-and-looper' compare equal."""
    return ' '.join(re.findall(r'[^\W_]+', text.replace('&', ' and ').lower()))


def phase_name(text):
    return words(re.sub(r'^Phase \d+\s*[—–:-]\s*', '', text))


class Page(html.parser.HTMLParser):
    """A built page's links with their place and label, and the heading behind each id."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.links, self.sections, self.title = [], {}, None
        self.stack, self.link, self.heading, self.waiting = [], None, None, []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        values = {k: v or '' for k, v in attrs}
        classes = set(values.get('class', '').split())
        if values.get('id'):
            self.sections[values['id']] = None
            self.waiting.append((values['id'], len(self.stack)))
        if tag in HEADINGS:
            self.heading = ['', [i for i, _ in self.waiting], tag]
        if tag == 'a' and 'href' in values:
            around = set().union(classes, *(c for _, c in self.stack))
            place = next((name for mark, name in PLACES if mark in around), 'text')
            self.link = {'place': place, 'href': values['href'], 'label': ''}
        if tag in VOID:
            self.waiting = [w for w in self.waiting if w[1] < len(self.stack)]
        else:
            self.stack.append((tag, classes))

    def handle_data(self, data):
        if self.link is not None:
            self.link['label'] += data
        if self.heading:
            self.heading[0] += data

    def handle_endtag(self, tag):
        if self.heading and tag == self.heading[2]:
            text = squash(self.heading[0])
            for i in self.heading[1]:
                self.sections[i] = text
            self.waiting = [w for w in self.waiting if w[0] not in self.heading[1]]
            if tag == 'h1' and self.title is None:
                self.title = text
            self.heading = None
        if tag == 'a' and self.link is not None:
            self.links.append({**self.link, 'label': squash(self.link['label'])})
            self.link = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                self.waiting = [w for w in self.waiting if w[1] < i]   # a closed element has no heading of its own
                break


class Mapping:
    """The reviewed expectations. `expect` never sees a link's address."""

    def __init__(self, data):
        self.topics = data['topics']
        self.titles = dict(data['site_pages'])
        self.order, self.phase_of = {}, {}
        for slug, topic in self.topics.items():
            self.titles[slug] = topic['title']
            self.order[slug] = [c for p in topic['phases'] for c in p['chapters']]
            for phase in topic['phases']:
                self.titles.update(phase['chapters'])
                self.phase_of.update(dict.fromkeys(phase['chapters'], phase['phase']))
        self.labels = {words(k): target(v) for k, v in data['labels'].items()}
        self.pages = {page: {k: [target(v) for v in (value if isinstance(value, list) else [value])] for k, value in entries.items()}
                      for page, entries in data['pages'].items()}
        self.review = data['review']
        self.names = collections.defaultdict(set)
        for page, title in self.titles.items():
            self.names[words(title)].add(page)
            self.names[words(page.split('/')[-1])].add(page)
        self.check(data)

    def check(self, data):
        """The mapping must be consistent in itself before it can judge anything."""
        chapters = [c for order in self.order.values() for c in order]
        faults = [f'{c} is listed twice' for c, n in collections.Counter(chapters).items() if n > 1]
        faults += [f'label "{k}" is listed twice' for k, n in collections.Counter(words(k) for k in data['labels']).items() if n > 1]
        faults += [f'{c} is not in topic {slug}' for slug, order in self.order.items() for c in order if not c.startswith(slug + '/')]
        every = [*self.labels.values(), *(t for e in self.pages.values() for ts in e.values() for t in ts), *(target(r['goes_to']) for r in self.review)]
        faults += [f'"{t}" is not a page in the mapping' for t in every if t.page not in self.titles and t.page != '*']
        faults += [f'page "{p}" is not in the mapping' for p in [*self.pages, *(r['page'] for r in self.review)] if p not in self.titles and p != '*']
        faults += [f'review entry "{r["label"]}" has no reason' for r in self.review if not r.get('why')]
        if faults:
            raise ValueError(f'{MAPPING.name}: ' + '; '.join(faults))

    def flagged(self, page, place, label):
        """The index of the review entry for this link, or None."""
        for i, entry in enumerate(self.review):
            if entry['page'] in (page, '*') and entry['label'] == label and entry.get('place', 'text') == place:
                return i
        return None

    def named(self, label, within=None):
        """The one page whose title or file name is exactly this label, or None when none or several fit."""
        found = {p for p in self.names.get(words(label), ()) if within is None or p.startswith(within + '/')}
        return found.pop() if len(found) == 1 else None

    def file(self, name, page):
        """The page a file name such as '../patterns/retry.md' means, seen from this page."""
        folder = posixpath.dirname(page)
        for guess in (posixpath.normpath(posixpath.join(folder, name)), re.sub(r'^(\.\./|\./)+', '', name)):
            if guess in self.titles:
                return guess
        tail = [p for p in self.titles if p.endswith('/' + posixpath.basename(name))]
        return tail[0] if len(tail) == 1 else None

    def expect(self, page, place, label, nth=0, sections=()):
        """(target or None, why) for a link, from its page, place and label. `sections` are this page's headings."""
        topic = page.split('/')[0]
        order = self.order.get(topic, [])
        if place == 'skip':
            return Target(page, '#main'), 'navigation'
        if place == 'brand':   # the name and logo in the top bar
            return Target(''), 'navigation'
        if place == 'breadcrumb' or place == 'footer':
            wanted = self.topics[topic]['title'] + ('' if place == 'breadcrumb' else ' learning path')
            return (Target(topic) if label == wanted else None), 'navigation'
        if place in ('outline', 'phone outline'):
            return Target(page, label), 'heading'
        if place == 'step bar':
            step = STEP.fullmatch(label)
            owner = page if page in self.phase_of else self.named('offline-sync')   # the design page shows that lesson's bar
            return (Target(owner, f'{step[1]}. {step[2]}') if step else None), 'heading'
        if place == 'start button':
            if label == 'Choose a phase':
                return Target(page, '#path-phases'), 'navigation'
            return (Target(order[0]) if order and label == f'Start with {self.titles[order[0]]} →' else None), 'navigation'
        if place == 'phase card':
            card, phases = CARD.fullmatch(label), self.topics[topic]['phases']
            if not card or not 0 < int(card[1]) <= len(phases):
                return None, 'navigation'
            phase = phases[int(card[1]) - 1]
            if phase_name(card[2]) != phase_name(phase['phase']) or int(card[3]) != len(phase['chapters']):
                return None, 'navigation'
            return (Target(page, phase['phase']) if card[4] == 'View sequence' else Target(next(iter(phase['chapters'])))), 'navigation'
        if place == 'previous or next':
            at = order.index(page)
            steps = {f'Previous lesson← {self.titles[order[at - 1]]}': order[at - 1]} if at else {}
            steps.update({f'Next lesson{self.titles[order[at + 1]]} →': order[at + 1]} if at + 1 < len(order)
                         else {f'Review the pathExplore {self.topics[topic]["title"]} phases →': topic})
            return (Target(steps[label]) if label in steps else None), 'navigation'
        entry = self.pages.get(page, {}).get(label)
        if entry:
            # One destination covers every link with this label; a list names each of them in reading order.
            return (entry[0] if len(entry) == 1 else entry[nth] if nth < len(entry) else None), 'page entry'
        if words(label) in self.labels:
            return self.labels[words(label)], 'label entry'
        name = FILE_NAME.fullmatch(label)
        if name:
            found = self.file(name[1], page)
            return (Target(found) if found else None), 'file name'
        found = self.named(label)
        if found is not None:
            return Target(found), 'title'
        return (Target(page, label) if label in sections else None), 'heading'


def same_section(wanted, anchor, heading, place):
    if wanted.startswith('#'):
        return anchor == wanted[1:]
    if heading is None:
        return False
    if place == 'step bar':   # the bar shows the time hint apart from the name
        return words(re.sub(r'\(~[^)]*min\)', '', heading)) == words(wanted)
    return words(heading) == words(wanted)


class Site:
    def __init__(self, dist=DIST, base='/', mapping=None):
        self.dist, self.base = Path(dist), base
        self.mapping = mapping or Mapping(json.loads(MAPPING.read_text(encoding='utf-8')))
        self.pages = {f.parent.relative_to(self.dist).as_posix().removeprefix('.'): Page(f.read_text(encoding='utf-8'))
                      for f in sorted(self.dist.rglob('index.html'))}
        text = (self.dist / 'nav-data.js').read_text(encoding='utf-8')
        self.catalog = json.loads(text.split('=', 1)[1].strip().rstrip(';'))

    def actual(self, page, href):
        """(page, anchor) for an internal address, or None for any other."""
        url = urllib.parse.urlsplit(urllib.parse.urljoin(f'https://site.invalid{self.base}{page + "/" if page else ""}', href))
        if url.netloc != 'site.invalid' or not url.path.startswith(self.base):
            return None
        return urllib.parse.unquote(url.path[len(self.base):]).removesuffix('index.html').strip('/'), urllib.parse.unquote(url.fragment)

    def check(self):
        m = self.mapping
        counts, problems = collections.Counter(), collections.defaultdict(list)
        review, unreviewed, plan, used = collections.defaultdict(list), collections.defaultdict(list), [], set()
        for page in sorted(set(self.pages) ^ set(m.titles)):
            problems[f'{page or "home page"} is {"built but not in the mapping" if page in self.pages else "in the mapping but not built"}'].append(page)
        for name, built in self.pages.items():
            if name not in m.titles:
                continue
            if built.title != m.titles[name]:
                problems[f'the page title is "{built.title}", not "{m.titles[name]}"'].append(name)
            seen = collections.Counter()
            for link in built.links:
                went = self.actual(name, link['href'])
                if went is None:
                    continue
                place, label = link['place'], link['label']
                nth = seen[place, label]
                seen[place, label] += 1
                counts['links'] += 1
                counts[place] += 1
                flag = m.flagged(name, place, label)
                if flag is not None:
                    want, why = target(m.review[flag]['goes_to']), 'review'
                    want = Target(name, want.section) if want.page == '*' else want
                    used.add(('review', flag))
                else:
                    want, why = m.expect(name, place, label, nth, set(built.sections.values()))
                    if why == 'page entry':
                        used.add((name, label))
                heading = self.pages[went[0]].sections.get(went[1]) if went[0] in self.pages else None
                shown = Target(went[0], (heading or '#' + went[1]) if went[1] else None)
                where = f'{place} link "{label}"'
                if want is None and place != 'text':
                    problems[f'{where} is not what the mapping has for this page'].append(name)
                elif want is None:
                    unreviewed[f'"{label}" leads to {shown}'].append(name)
                elif want.page != went[0] or want.section and not same_section(want.section, went[1], heading, place):
                    problems[f'{where} leads to {shown}, not {want}'].append(name)
                elif went[1] and not want.section:
                    unreviewed[f'"{label}" leads to the right chapter, {want.page}, but its section "{shown.section}" has no entry'].append(name)
                else:
                    counts['review' if flag is not None else 'matched'] += 1
                    if flag is not None:
                        review[flag].append(name)
                if want is not None and place not in OWN_PAGE:
                    plan.append({'page': name, 'place': place, 'label': label, 'nth': nth, 'to': want.page, 'title': m.titles[want.page],
                                 'section': want.section, 'anchors': self.anchors(want, place), 'why': why,
                                 'anySection': bool(went[1]) and not want.section})   # listed as unreviewed, so not a fault in Chrome
        self.topic_list(problems, counts, plan)
        if '' in m.titles:
            plan.append({'page': next(iter(m.topics)), 'place': 'topic list start', 'group': 'all', 'label': 'Choose a learning path →', 'nth': 0, 'to': '', 'title': m.titles[''], 'section': None, 'anchors': [], 'why': 'navigation'})
        for i, entry in enumerate(m.review):
            if ('review', i) not in used:
                problems[f'the review entry for "{entry["label"]}" matches no link: remove it'].append(entry['page'])
        for page, entries in m.pages.items():
            for label in entries:
                if (page, label) not in used:
                    problems[f'the entry for "{label}" matches no link on this page: remove it'].append(page)
        choose_landings(plan)
        return {'counts': counts, 'problems': dict(problems), 'review': dict(review), 'unreviewed': dict(unreviewed), 'plan': plan}

    def anchors(self, want, place):
        """Every address on the expected page that means the expected section."""
        built = self.pages.get(want.page)
        return [i for i, heading in built.sections.items() if same_section(want.section, i, heading, place)] if built and want.section else []

    def topic_list(self, problems, counts, plan):
        """app.js builds the Topics menu from nav-data.js, so its order, phases and labels are checked there."""
        m = self.mapping
        if [t['slug'] for t in self.catalog] != list(m.topics):
            problems['the topic list does not hold the mapped topics in order'].append('topic list')
        for topic in self.catalog:
            slug, group = topic['slug'], topic['title']
            order = m.order.get(slug, [])
            paths = [c['path'].removesuffix('.md') for c in topic['chapters']]
            if words(group) != words(m.topics.get(slug, {}).get('title', '')) or paths != order:
                problems[f'topic "{group}" does not list the mapped chapters in order'].append('topic list')
            items = [('Learning path', slug)]
            for chapter, path in zip(topic['chapters'], paths):
                counts['links'] += 1
                counts['topic list'] += 1
                want = m.named(chapter['title'], within=slug)
                if want != path or chapter.get('section') != m.phase_of.get(path):
                    problems[f'topic list entry "{chapter["title"]}" under "{chapter.get("section")}" leads to {path}, not {want} under "{m.phase_of.get(want)}"'].append('topic list')
                else:
                    counts['matched'] += 1
                items.append((chapter['title'], want or path))
            # The link above the list leads to the open topic's learning path, or home while all topics are shown.
            if slug in m.topics:
                plan.append({'page': slug, 'place': 'topic list start', 'label': f'{group} learning path →', 'nth': 0, 'to': slug, 'title': m.titles[slug], 'section': None, 'anchors': [], 'why': 'navigation'})
            others = [s for s in m.topics if s != slug]
            for label, to in items:
                if to in m.titles and others:   # clicked from another topic, where no chapter is the open page
                    plan.append({'page': others[0], 'place': 'topic list', 'group': group, 'label': label, 'nth': 0, 'to': to, 'title': m.titles[to], 'section': None, 'anchors': [], 'why': 'navigation'})


def choose_landings(plan):
    """Mark the clicks that open their page for real. Every other click is stopped once Chrome says where it goes.

    Chosen: every ANR link, every link on the home and design pages, every phase card and start button, each kind of
    navigation link once in each topic, each reviewed entry once, and each page and section that any link leads to.
    """
    done = set()
    for item in plan:
        topic, place, goal = item['page'].split('/')[0], item['place'], (item['to'], item['section'])
        kind = (place, topic, item['label'].split(' ')[0] if place == 'previous or next' else item.get('group'))
        marks = {('kind', kind)} if place != 'text' else set()
        if item['why'] in ('label entry', 'page entry', 'review') and place == 'text':
            marks.add(('entry', item['label'], goal))
        if item['to'] != item['page']:
            marks.add(('goal', goal))
        always = item['to'] == ANR or topic in ('', 'design-system') or place in ('phase card', 'start button')
        item['land'] = always or not marks <= done
        if item['land']:
            done |= marks


def lines(found, limit=12):
    """One line for each finding, with the first pages it is on."""
    out = []
    for text, pages in sorted(found.items()):
        more = f' and {len(pages) - 3} more' if len(pages) > 3 else ''
        out.append(f'{text} (on {", ".join(p or "home page" for p in pages[:3])}{more})')
    return out if limit is None else out[:limit] + ([f'… and {len(out) - limit} more'] if len(out) > limit else [])


def summary(result):
    c = result['counts']
    return (f'Destinations: {c["matched"]} of {c["links"]} internal links lead where the reviewed mapping says; '
            f'{c["review"]} wait for human review ({len(result["review"])} entries); {sum(map(len, result["unreviewed"].values()))} are not yet reviewed.')


def require(dist, base):
    """Fail the build when a link leads to the wrong page or section."""
    result = Site(dist, base).check()
    if result['problems']:
        raise ValueError(f'{len(result["problems"])} link destination problems in the built site:\n  ' + '\n  '.join(lines(result['problems'])))
    print(summary(result))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dist', default=str(DIST))
    parser.add_argument('--list', action='store_true', help='list the links that wait for a person')
    parser.add_argument('--plan', help='write the expected result of each click to this file')
    args = parser.parse_args(argv)
    base = re.search(r'data-base="([^"]*)"', (Path(args.dist) / 'kotlin/index.html').read_text(encoding='utf-8'))[1]
    site = Site(args.dist, base)
    result = site.check()
    if args.plan:
        Path(args.plan).parent.mkdir(parents=True, exist_ok=True)
        Path(args.plan).write_text(json.dumps({'base': base, 'places': PLACES, 'review': [
            {**site.mapping.review[i], 'pages': len(pages)} for i, pages in sorted(result['review'].items())],
            'unreviewed': lines(result['unreviewed'], None), 'counts': result['counts'], 'clicks': result['plan'],
            'linksOnPage': {name: sum(link['place'] not in OWN_PAGE and site.actual(name, link['href']) is not None for link in page.links) for name, page in site.pages.items()}}, ensure_ascii=False))
    if args.list:
        print('Waiting for human review:')
        for i, pages in sorted(result['review'].items()):
            entry = site.mapping.review[i]
            print(f'  "{entry["label"]}" on {entry["page"] if entry["page"] != "*" else f"{len(pages)} pages"} leads to {entry["goes_to"]}\n      {entry["why"]}')
        print('Not yet reviewed:')
        print('\n'.join('  ' + line for line in lines(result['unreviewed'], None)) or '  none')
    for line in lines(result['problems'], None if args.list else 12):
        print('  ' + line)
    print(summary(result))
    return 1 if result['problems'] else 0


if __name__ == '__main__':
    sys.exit(main())
