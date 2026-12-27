from unittest import TestCase
from unittest.mock import patch
from app import web, retrieval, guard
from app.storage import Library

class FastTest(TestCase):
    def setUp(self):
        self.db=Library(':memory:')
        self.addCleanup(self.db.db.close)
        self.article=dict(title="ДЕПРЕССИЯ И АНТИДЕПРЕССАНТЫ",tags=["антидепрессанты"],authors=["Любин Г. С."],
                          abstract="Обзор научных работ.",text="В статье рассматриваются побочные эффекты.",
                          url="https://cyberleninka.ru/article/n/test")
        self.db.save(self.article)

    def test_title(self):
        for q in ["антидепрессанты","об антидепрессантах","депрессия и антидепрессанты"]:
            self.assertIn(self.article["title"],web.render("library",self.db,filters=dict(field="tags",q=q)))
        with patch("app.web.find_articles",side_effect=RuntimeError("403")):
            self.assertIn(self.article["title"],web.perform("find",self.db,dict(query="антидепрессанты")))

    def test_fast(self):
        with patch('app.retrieval.vectors',side_effect=AssertionError):
            for q in ["Что говорится в статье про антидепрессанты?", "Какие побочные эффекты у антидепрессантов?"]:
                results=retrieval.retrieve(self.db,q,"ask",3,.35,pool_size=10)
                self.assertEqual(results[0][1][0]["title"],self.article["title"])

    def test_detail(self):
        with patch('app.retrieval.vectors',side_effect=lambda texts,*a:[[0.] for _ in texts]),patch('app.retrieval.reranker') as rank:
            rank.return_value.predict.side_effect=lambda items:[1]*len(items)
            self.assertTrue(retrieval.retrieve(self.db,"антидепрессанты","ask",5,.35))

    def test_user_question(self):
        q="есть ли статья про золофт или другие антидепрессанты?"
        with patch("app.web.retrieve",side_effect=AssertionError), patch("app.web.answer",side_effect=AssertionError):
            result=web.perform("ask",self.db,{"query":q})
            self.assertIn("«золофт» — совпадений",result)
            self.assertIn("«антидепрессанты» — в названии или тегах: 1",result)
            self.assertIn(self.article["title"],result)
            self.db.save(dict(self.article,text="В тексте упоминается Золофт."),refresh=True)
            result=web.perform("ask",self.db,{"query":q})
            self.assertIn("«золофт» — в названии или тегах: 0. Только в тексте или аннотации: 1",result)
