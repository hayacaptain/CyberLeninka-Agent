import os
import unittest
from unittest.mock import patch
from playwright.sync_api import Browser
from app.web import perform
from app.storage import Library

class FirefoxTest(unittest.TestCase):
    @patch.dict(os.environ, CYBERLENINKA_READER="firefox")
    def test_selection(self):
        library = Library(":memory:")
        self.addCleanup(library.db.close)
        hits = []
        rows = [dict(title="Метод Выготского", abstract="", url="https://cyberleninka.ru/article/n/test-"+str(i)) for i in range(3)]
        def route(r):
            hits.append(r.request.url)
            if len(hits) == 2:
                return r.fulfill(status=403, body="Forbidden")
            r.fulfill(content_type="text/html; charset=utf-8", body="""<meta name="citation_title" content="Метод Выготского">
            <div itemprop="articleBody"></div>
            <script>setTimeout(()=>document.querySelector("div").textContent="Полный текст", 100)</script>""")
        create = Browser.new_page
        def page(browser, **kwargs):
            result = create(browser, **kwargs)
            result.route("**/*",route)
            return result
        with patch("app.discovery.candidates",return_value=rows), patch.object(Browser,"new_page",page):
            fields = dict(query="Выготский")
            self.assertIn("Метод Выготского",perform("find",library,dict(fields,preview="on")))
            self.assertFalse(hits)
            result = perform("find",library,fields)
            self.assertIn("HTTP 403",result)
            self.assertEqual(result.count("Добавить текст вручную"),1)
            self.assertEqual(result.count("Повторить попытку"),1)
            self.assertEqual(result.count("Добавить в библиотеку"),1)
            self.assertEqual(len(hits),2)
            self.assertEqual([a["text"] for a in library.articles()],["Полный текст"])
