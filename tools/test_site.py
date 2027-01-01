"""The public pages in docs/: what a search engine and a visitor without JavaScript get, and that no link leads nowhere."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urldefrag
import xml.etree.ElementTree as ET

DOCS = Path(__file__).resolve().parents[1]/'docs'
SITE = 'https://mlyengineering.github.io/catre/'
PAGES = sorted(DOCS.glob('*.html'))+[DOCS/'cad/index.html']
GUIDES = ('create-catpart-without-catia.html', 'freecad-to-catpart.html', 'catscript-sketch-pad-hole.html', 'step-to-catpart.html')
# Nothing in this repository supports these.
NEVER = ('catia compatible', 'catia-compatible', 'tested in catia', 'catia alternative', 'lossless', 'any catpart', 'certified')


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.h1, self.links, self.ids, self.meta, self.canonical, self.title, self.data, self.images = 0, [], set(), {}, None, '', [], []
        self.inside, self.drawing = None, False
        self.feed(path.read_text(encoding='utf-8'))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.drawing = self.drawing or tag == 'svg'
        self.h1 += tag == 'h1'
        if 'id' in a:
            self.ids.add(a['id'])
        if tag == 'a' and 'href' in a or tag == 'link' and 'href' in a:
            self.links.append(a['href'])
        if tag in ('img', 'script') and 'src' in a:
            self.links.append(a['src'])
        if tag == 'img':
            self.images.append(a)
        if tag == 'meta':
            self.meta[a.get('name') or a.get('property')] = a.get('content')
        if tag == 'link' and a.get('rel') == 'canonical':
            self.canonical = a['href']
        self.inside = 'title' if tag == 'title' else 'data' if a.get('type') == 'application/ld+json' else None

    def handle_data(self, text):
        if self.inside == 'title' and not self.drawing:
            self.title += text
        if self.inside == 'data':
            self.data.append(json.loads(text))

    def handle_endtag(self, tag):
        self.inside = None


def address(path):
    name = path.relative_to(DOCS).as_posix()
    return SITE+re.sub(r'(^|/)index\.html$', r'\1', name)


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {p: Page(p) for p in PAGES}

    def test_every_page_says_what_it_is(self):
        titles = [p.title for p in self.pages.values()]
        self.assertEqual(len(set(titles)), len(titles))
        for path, p in self.pages.items():
            with self.subTest(path.name):
                self.assertEqual((p.h1, p.canonical, p.meta.get('og:url')), (1, address(path), address(path)))
                self.assertTrue(10 < len(p.title) <= 65, len(p.title))
                self.assertTrue(40 <= len(p.meta['description']) <= 160, len(p.meta['description']))
                self.assertTrue(p.meta.get('og:image', '').startswith(SITE) and (DOCS/p.meta['og:image'][len(SITE):]).exists())
                self.assertTrue(all('alt' in i and 'width' in i and 'height' in i for i in p.images))

    def test_the_map_of_the_site_holds_every_page(self):
        found = ET.parse(DOCS/'sitemap.xml').getroot()
        self.assertEqual(sorted(e[0].text for e in found), sorted(map(address, self.pages)))
        self.assertTrue(all(re.fullmatch(r'\d{4}-\d\d-\d\d', e[1].text) for e in found))

    def test_no_link_leads_nowhere(self):
        for path, p in self.pages.items():
            for link in p.links:
                target, part = urldefrag(link)
                blob = re.match(r'https://github\.com/MLYengineering/catre/(?:blob|tree)/main/(.+)', target)
                if blob:
                    self.assertTrue((DOCS.parent/unquote(blob[1])).exists(), f'{path.name}: {link}')
                if re.match(r'[a-z]+:', target):
                    continue
                file = (path.parent/unquote(target)).resolve() if target else path
                file = file/'index.html' if file.is_dir() else file
                self.assertTrue(file.is_file(), f'{path.name}: {link}')
                if part and file in self.pages:
                    self.assertIn(part, self.pages[file].ids, f'{path.name}: {link}')

    def test_the_guides_state_what_is_open_first(self):
        for name in GUIDES:
            text = (DOCS/name).read_text(encoding='utf-8')
            self.assertLess(text.index('class="status"'), text.index('<h2>'), name)
            self.assertIn('cad/', self.pages[DOCS/name].links)
        for path in PAGES:
            text = re.sub(r'\s+', ' ', path.read_text(encoding='utf-8').lower())
            for claim in NEVER:
                self.assertNotIn(claim, text, path.name)

    def test_the_program_is_described_without_javascript(self):
        text = (DOCS/'cad/index.html').read_text(encoding='utf-8')
        intro = text[text.index('id="intro"'):text.index('id="waittext"')]
        self.assertIn('no CATIA has opened one yet', intro)
        data, = self.pages[DOCS/'cad/index.html'].data
        self.assertEqual((data['@type'], data['offers']['price']), ('WebApplication', '0'))
        self.assertFalse({'aggregateRating', 'review'} & set(data))

    def test_the_listing_is_the_file_it_offers(self):
        import html
        macro = (DOCS/'plate-with-hole.CATScript').read_bytes().decode('latin1').replace('\r\n', '\n')
        lines = {l.strip() for l in macro.split('\n')}
        page = (DOCS/'catscript-sketch-pad-hole.html').read_text(encoding='utf-8')
        shown = [html.unescape(b) for b in re.findall(r'<pre><code>(.*?)</code></pre>', page, re.S)]
        self.assertGreater(len(shown), 8)
        for block in shown:
            for line in block.split('\n'):
                self.assertIn(line.strip(), lines)


if __name__ == '__main__':
    unittest.main()
