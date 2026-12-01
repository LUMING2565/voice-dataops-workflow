import unittest
from voicedataops.core import estimate,asr_metrics,sample_ids
from voicedataops import db
class CoreTests(unittest.TestCase):
    def test_estimate(self):
        rates=dict(collection=100,processing=20,per_file=1,annotation=80,inspection=40,management=15,cloud=5)
        r=estimate(10,100,1,.2,rates,.25,8,.2)
        self.assertEqual(r['total'],2380); self.assertEqual(r['quote'],2975); self.assertEqual(r['days'],5)
    def test_edit(self):
        m=asr_metrics('a b c','a x c d'); self.assertEqual((m['WER']['S'],m['WER']['D'],m['WER']['I']),(1,0,1)); self.assertAlmostEqual(m['WER']['rate'],2/3)
        self.assertIsNone(asr_metrics('','abc')['CER']['rate'])
    def test_sampling(self):
        rows=[{'id':i,'status':str(i%2)} for i in range(10)]; a=sample_ids(rows,4,'分层'); self.assertEqual(a,sample_ids(rows,4,'分层')); self.assertEqual(len({x['id'] for x in a}),4)
    def test_db_init_idempotent(self):
        import tempfile
        from pathlib import Path
        old=db.DB
        with tempfile.TemporaryDirectory() as tmp:
            db.DB=Path(tmp)/'test.db'
            try:
                db.init(); db.init(); self.assertEqual(len(db.query('SELECT * FROM projects')),1); self.assertEqual(len(db.query('SELECT * FROM audio')),100)
            finally: db.DB=old
if __name__=='__main__': unittest.main()
