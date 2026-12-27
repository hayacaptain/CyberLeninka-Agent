from unittest import TestCase
from app.terminology import resolve, normalized_terms
from app import web
from app.storage import Library

class Context(TestCase):
    def setUp(self):
        self.docs = [
            dict(title="Пограничное расстройство личности (ПРЛ)",abstract="Эмоции и самоповреждения"),
            dict(title="Параметры радиолокационной линии (ПРЛ)",abstract="Сигнал антенны"),
            dict(title="Опытно-конструкторские работы (ОКР)",abstract="Разработка двигателя"),
            dict(title="Обсессивно-компульсивное расстройство (ОКР)",abstract="Навязчивые мысли")]
    def test_context(self):
        for i,q in enumerate(["самоповреждения при прл","антенны ПРЛ","ОКР двигателя","навязчивые мысли при окр"]):
            result,unknown=resolve(q,self.docs)
            self.assertFalse(unknown)
            self.assertIn(self.docs[i]["title"].split(" (")[0].replace("-"," ").lower(),result.lower())
    def test_unknown(self):
        self.assertIn("искусственный интеллект",resolve("безопасность ИИ",[])[0])
        self.assertEqual(resolve("прл",[]),("прл",{}))
        self.assertNotEqual(normalized_terms("окр"),normalized_terms("обсессивно компульсивное расстройство"))
    def test_ask(self):
        lib=Library(":memory:")
        self.addCleanup(lib.db.close)
        for i,a in enumerate(self.docs):
            lib.save(dict(a,tags=[],text="",url="https://cyberleninka.ru/article/n/test"+str(i)))
        result=web.perform("ask",lib,dict(query="Что такое ПРЛ?"))
        self.assertIn("Уточни",result)

    def test_direct_detail(self):
        from app.retrieval import retrieve
        from unittest.mock import patch
        lib=Library(":memory:")
        self.addCleanup(lib.db.close)
        lib.save(dict(self.docs[0],text="Самоповреждения при пограничном расстройстве личности изучались в исследовании.",tags=[],url="https://cyberleninka.ru/article/n/demo"))
        with patch("app.retrieval.vectors",side_effect=AssertionError):
            self.assertTrue(retrieve(lib,"Причина самоповреждений при ПРЛ?","ask",5,.35,pool_size=12))
