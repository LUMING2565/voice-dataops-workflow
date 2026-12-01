import tempfile
from pathlib import Path
import numpy as np
import pytest
sf=pytest.importorskip('soundfile')
pytest.importorskip('librosa')
from voicedataops.audio import analyze, vad, features

def test_audio_pipeline():
    sr=16000
    signal=np.concatenate([np.zeros(sr//2), .25*np.sin(2*np.pi*220*np.arange(sr)/sr), np.zeros(sr//2)]).astype('float32')
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'synthetic.wav'; sf.write(path,signal,sr)
        info=analyze(path,16000)
        assert info['duration']==2 and info['sr']==16000 and not info['issues']
        spans=vad(path,min_len=.2,min_silence=.1,padding=0)
        assert len(spans)==1 and spans[0][0]<.6 and spans[0][1]>1.4
        values=features(path,*spans[0],'speech')
        assert abs(values['f0_hz_median_yin_unvoiced_unfiltered']-220)<15
        assert 'cog_hz' not in values
        assert 'cog_hz' in features(path,*spans[0],'擦音')
