import unittest
from unittest.mock import patch
from app.web import render, perform
from app.storage import Library
from app.source import AccessDenied

class SelectionTest(unittest.TestCase):
    def test_cards(self):
        db = Library(':memory:')
        self.addCleanup(db.db.close)
        rows = [dict(title="Социальная психология", abstract="", url="https://cyberleninka.ru/article/n/test-"+str(i)) for i in range(2)]
        with patch("app.web.random.choices",side_effect=lambda rows, **kw: rows[:1]), patch("app.discovery.candidates",return_value=rows), patch("app.discovery.article_reader",side_effect=AssertionError):
            perform("recommend",db,{})
            self.assertEqual(db.recommendation()["url"],rows[0]["url"])
            perform("recommend",db,rows[0])
            self.assertEqual(db.recommendation()["url"],rows[1]["url"])
            page = render("recommendations",db)
            self.assertIn("Добавить в библиотеку",page)
            self.assertNotIn("Добавить текст вручную",page)
            self.assertIn("Следующая статья",page)
        with patch('app.web.fetch',side_effect=AccessDenied("HTTP 403")):
            fields = dict(rows[1],origin="recommendations")
            page = render("recommendations",db,perform("retry",db,fields),fields)
            self.assertIn("Добавить текст вручную",page)
            self.assertEqual(page.count("<article"),1)
            self.assertIn("Подробнее",page)
        self.assertFalse(db.articles())
        for _ in range(2):
            perform('paste',db,dict(fields,text="Полный текст. "*20))
        self.assertEqual(len(db.articles()),1)
        page = render("recommendations",db)
        self.assertIn("✓ Добавлено в библиотеку",page)
        self.assertNotIn("Добавить текст вручную",page)
        self.assertIn("Введите вашу тему",render("profile",db))
        for tab in ["find","ask"]:
            self.assertIn("Введите ваш запрос",render(tab,db))

    def test_topic_mode(self):
        db = Library(':memory:')
        self.addCleanup(db.db.close)
        db.prefer("психология",3)
        rows = [dict(title="Психология",abstract="",url=f"https://cyberleninka.ru/article/n/topic-{i}") for i in range(3)]
        with patch("app.discovery.candidates",return_value=rows):
            perform("recommend",db,{"topic":"психология"})
            perform("recommend",db,{"url":rows[0]["url"]})
            self.assertEqual(db.recommendation()["_topic"],"психология")
            self.assertEqual(db.recommendation()["url"],rows[1]["url"])
            perform("recommend",db,{"mode":"random"})
            self.assertEqual(db.recommendation()["_topic"],"")
            self.assertFalse(db.articles())
