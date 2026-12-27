import tempfile
import unittest
from unittest.mock import patch
from app import background
from app.storage import Library

class BackgroundTest(unittest.TestCase):
    def test_index(self):
        with tempfile.TemporaryDirectory() as d:
            path=d+'/test.db'
            db=Library(path)
            db.save(dict(title='Тест',url='test',abstract='',text=' '.join(['текст']*190)))
            db.db.close()
            with patch('app.background.vectors') as encode:
                background.index_library(path)
                self.assertEqual(len(encode.call_args.args[0]),2)
