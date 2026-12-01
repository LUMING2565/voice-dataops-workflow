import io, sys, types, unittest
from unittest.mock import patch
from voicedataops import db, audio

class Upload:
    def __init__(self,name,content): self.name=name; self.content=content
    def getvalue(self): return self.content

class SessionTests(unittest.TestCase):
    def tearDown(self): db.clear_session_context()
    def test_isolation_and_idempotent_demo(self):
        one={}; two={}
        db.configure_session(one); db.init(); db.init()
        self.assertEqual(len(db.query('SELECT * FROM audio')),100)
        self.assertEqual(len(db.query('SELECT DISTINCT batch FROM audio')),3)
        self.assertEqual(len(db.query('SELECT * FROM annotations')),15)
        self.assertEqual(len(db.query('SELECT DISTINCT annotator FROM annotations')),5)
        db.execute("INSERT INTO projects(name) VALUES('secret')")
        db.configure_session(two); db.init()
        self.assertEqual(len(db.query('SELECT * FROM projects')),1)
        db.configure_session(one); self.assertEqual(len(db.query('SELECT * FROM projects')),2)
        one['_voice_tempdir'].cleanup(); two['_voice_tempdir'].cleanup()
    def test_upload_limits_and_confined_filename(self):
        state={}; db.configure_session(state); db.init()
        self.assertEqual(audio.safe_filename('../../private.wav'),'private.wav')
        fake=types.SimpleNamespace(info=lambda p:types.SimpleNamespace(format='WAV',frames=100,samplerate=16000,channels=1,duration=1))
        result={'duration':1,'sr':16000,'channels':1,'subtype':'PCM_16','size':4,'metrics':{},'issues':[]}
        with patch.dict(sys.modules,{'soundfile':fake}),patch('voicedataops.audio.analyze',return_value=result):
            aid=audio.save_uploaded_audio(1,Upload('../../private.wav',b'RIFF'))
            stored=db.query('SELECT * FROM audio WHERE id=?',(aid,))[0]
            self.assertEqual(stored['filename'],'private.wav'); self.assertTrue(stored['path'].startswith(str(db.upload_dir())))
            with self.assertRaises(ValueError): audio.save_uploaded_audio(1,Upload('private.wav',b'RIFF'))
            with self.assertRaises(ValueError): audio.save_uploaded_audio(1,Upload('big.wav',b'x'*(audio.MAX_UPLOAD_BYTES+1)))
            with self.assertRaises(ValueError): audio.save_uploaded_audio(1,Upload('evil.exe',b'x'))
        state['_voice_tempdir'].cleanup()
    def test_reject_content_mismatch_and_long_duration(self):
        state={}; db.configure_session(state); db.init()
        fake=types.SimpleNamespace(info=lambda p:types.SimpleNamespace(format='FLAC',frames=100,samplerate=16000,channels=1,duration=1))
        with patch.dict(sys.modules,{'soundfile':fake}):
            with self.assertRaises(ValueError): audio.save_uploaded_audio(1,Upload('bad.wav',b'bad'))
        self.assertEqual(list(db.upload_dir().iterdir()),[])
        fake.info=lambda p:types.SimpleNamespace(format='WAV',frames=100,samplerate=16000,channels=1,duration=121)
        with patch.dict(sys.modules,{'soundfile':fake}):
            with self.assertRaises(ValueError): audio.save_uploaded_audio(1,Upload('long.wav',b'long'))
        self.assertEqual(list(db.upload_dir().iterdir()),[])
        state['_voice_tempdir'].cleanup()
if __name__=='__main__': unittest.main()
