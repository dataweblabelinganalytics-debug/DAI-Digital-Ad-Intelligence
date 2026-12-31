"""Final adapter text must not leak evidence from adjacent events."""
import json
import pytest
from digital_content_detection.logging_api import local_media
from test_routing import layered, setup, begin, mark, worker_once, attempts


@pytest.mark.parametrize('provider', ['openai', 'gemini'])
def test_selected_words_and_ocr(monkeypatch, layered, provider):
    u, home, rec, mock = setup(monkeypatch, provider, layered[0])
    monkeypatch.setenv('DAI_LOCAL_OCR', '1')
    monkeypatch.setenv('DAI_LOCAL_ASR', '1')
    requested = []

    def speech(path, folder, recording, lo, hi):
        requested.append((lo, hi))
        return dict(state='TRANSCRIBED', words=[
            dict(lo=-100, hi=50, language='en', text='outside-left'),
            dict(lo=100, hi=550, language='hi', text='नमस्ते'),
            dict(lo=700, hi=950, language='en', text='India'),
            dict(lo=3980, hi=4150, language='en', text='outside-right')])

    monkeypatch.setattr(local_media.speech_cache, 'transcribe', speech)
    monkeypatch.setattr(local_media, 'read_ocr', lambda folder: {
        0: [dict(x=.25, y=.5, text='offer 99')],
        4000: [dict(x=.25, y=.5, text='outside-end')]})
    review, = begin(u, home, rec, [mark(u, rec, 1, 5)], mock)
    assert requested == [(1000, 5000)]
    assert worker_once(home, mock=mock)
    assert attempts(home)[0][0] == 'SUGGESTED'
    data, frames, audio = mock.calls[0]
    assert 'outside-' not in json.dumps(data)
    ev, = data['evidence']
    assert ev['transcript'] == ev['mixed'] == 'नमस्ते India'
    assert ev['roman_hindi'] and ev['ocr_text'] == ['offer 99']
    assert u.call('/reviews/' + review['id'])['state'] == 'OPEN'
