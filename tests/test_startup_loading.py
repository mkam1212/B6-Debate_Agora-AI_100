"""The published page must fetch each startup module once, without discovery delays."""
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from server.gizmoapp_server import create_app


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.preloads = []
        self.entry = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'link' and attrs.get('rel') == 'modulepreload':
            self.preloads.append(attrs['href'])
        if tag == 'script' and attrs.get('type') == 'module':
            self.entry = attrs['src']


class StartupLoadingTests(unittest.TestCase):
    def test_every_import_is_preloaded_once_with_the_exact_same_url_under_each_mount(self):
        with tempfile.TemporaryDirectory() as temporary:
            for prefix, script_name in [('', ''), ('/agora', ''), ('', '/school/member-preview')]:
                with self.subTest(prefix=prefix, script_name=script_name):
                    app = create_app({'TESTING': True, 'AUTO_MIGRATE': True,
                                      'DB_PATH': Path(temporary) / 'startup.sqlite',
                                      'SECRET_KEY': 'fictional-startup-test', 'URL_PREFIX': prefix}, shell_variant='text')
                    client = app.test_client()
                    def request(url):
                        local = url[len(script_name):] if script_name else url
                        return client.get(local, environ_overrides={'SCRIPT_NAME': script_name})
                    page = request(prefix + script_name + '/app')
                    self.assertEqual(page.status_code, 200)
                    links = PageLinks(); links.feed(page.text)
                    self.assertIsNotNone(links.entry)
                    self.assertEqual(len(links.preloads), len(set(links.preloads)))
                    found = set()
                    def visit(url):
                        if url in found:
                            return
                        found.add(url)
                        self.assertTrue(url.startswith((prefix or script_name) + '/app/'), url)
                        response = request(url)
                        self.assertEqual(response.status_code, 200, url)
                        self.assertIn('javascript', response.content_type)
                        self.assertNotIn('Set-Cookie', response.headers)
                        for dependency in re.findall(r'^import[^\n]*?from\s+[\'"]([^\'"]+)[\'"]', response.text, re.MULTILINE):
                            self.assertTrue(dependency.startswith('.'), dependency)
                            visit(urljoin(url, dependency))
                        response.close()
                    visit(links.entry)
                    self.assertEqual(set(links.preloads), found)
                    self.assertEqual(len(found), len({urlsplit(url).path for url in found}), 'One module has multiple cache identities')
                    self.assertEqual(set(request(prefix + script_name + '/api/account/session').json),
                                     {'csrfToken', 'invitation', 'starterAllowance', 'usage', 'user'})


if __name__ == '__main__':
    unittest.main()
