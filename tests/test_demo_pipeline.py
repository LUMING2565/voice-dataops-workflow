import io
import numpy as np
import soundfile as sf
from voicedataops import db, audio, core

def test_upload_to_processing_and_review():
    class Upload:
        name='test.wav'
        def getvalue(self): return data
    samples=np.r_[np.zeros(8000), .2*np.sin(2*np.pi*220*np.arange(16000)/16000),np.zeros(8000)].astype('float32')
    buf=io.BytesIO(); sf.write(buf,samples,16000,format='WAV',subtype='PCM_16'); data=buf.getvalue()
    state={}; db.configure_session(state)
    try:
        db.init(); aid=audio.save_uploaded_audio(1,Upload())
        a=db.query('SELECT * FROM audio WHERE id=?',(aid,))[0]
        spans=audio.vad(a['path'],min_len=.2,min_silence=.1,padding=0)
        assert len(spans)==1
        features=audio.features(a['path'],*spans[0],'speech')
        assert abs(features['f0_hz_median_yin_unvoiced_unfiltered']-220)<15
        sid=db.execute('INSERT INTO segments(audio_id,start,end) VALUES(?,?,?)',(aid,*spans[0]))
        db.execute('INSERT INTO annotations(segment_id,human,status) VALUES(?,?,?)',(sid,'测试标注','待复核'))
        db.execute('INSERT INTO inspections(segment_id,level,result,reviewer,note,created) VALUES(?,?,?,?,?,?)',(sid,'L3','通过','测试员','测试',db.now()))
        assert db.query('SELECT result FROM inspections WHERE segment_id=?',(sid,))[0]['result']=='通过'
        assert core.asr_metrics('a b','a c')['WER']['rate']==.5
    finally:
        db.clear_session_context(); state['_voice_tempdir'].cleanup()
