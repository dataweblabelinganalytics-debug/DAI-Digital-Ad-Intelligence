from digital_content_detection.logging_api import local_media, speech_cache


def test_speech_only_covers_selected_union(tmp_path, monkeypatch):
    calls = []

    def transcribe(path, home, rec, lo, hi):
        calls.append((lo, hi))
        return dict(state='TRANSCRIBED', namespace='fixture', missing_audio=[],
                    words=[dict(lo=100, hi=200, text='sample')])

    monkeypatch.setattr(speech_cache, 'transcribe', transcribe)
    rec = dict(id='r', media_version='m', has_audio=True)
    result = local_media.transcript_options(
        tmp_path, rec, 1000, 10000, dict(speech=True),
        ranges=[(7000, 8000), (1000, 3000), (2000, 4000), (7000, 8000)])
    assert calls == [(1000, 4000), (7000, 8000)]
    assert [(w['lo'], w['hi']) for w in result['words']] == [(100, 200), (6100, 6200)]
    assert result['asr'] == 'TRANSCRIBED'


def test_speech_disabled_never_transcribes(tmp_path, monkeypatch):
    def unexpected(*args):
        raise AssertionError('unexpected transcription')

    monkeypatch.setattr(speech_cache, 'transcribe', unexpected)
    rec = dict(id='r', media_version='m', has_audio=True)
    result = local_media.transcript_options(
        tmp_path, rec, 0, 5000, dict(speech=False), ranges=[(1000, 2000)])
    assert result['asr'] == 'DISABLED' and result['words'] == []
