"""Keep the direct media contracts on the current Bailian client."""
import pytest

from understanding import bailian


def test_call_video_url_model_forwards_frame_budget_and_usage(monkeypatch):
    captured = {}

    def post(payload, *, timeout):
        captured.update(payload)
        return bailian.BailianResponse('ok', 'Bailian fixture', {'total_tokens': 14}, .1, {})

    monkeypatch.setattr(bailian, '_post_multimodal_generation', post)
    monkeypatch.setattr(bailian.get_usage_tracker(), 'record', lambda **kwargs: kwargs)
    url = 'https://cdn.example.test/video.mp4'
    text, provider, usage = bailian.call_video_url_model(url, prompt='describe', max_frames=8,
                                                       fps=1, max_pixels=1280*720)
    assert text == 'ok' and provider == 'Bailian fixture' and usage['total_tokens'] == 14
    parts = captured['input']['messages'][0]['content']
    assert '只根据输入媒体和文字回答' in parts[0]['text']
    assert parts[1:] == [
        {'video':url, 'num_frames':8, 'fps':1.0, 'max_pixels':1280*720}, {'text':'describe'}]


def test_audio_url_payload_preserves_prompt():
    url = 'https://cdn.example.test/audio.mp3'
    payload = bailian.build_multimodal_payload(model=bailian.DEFAULT_VL_MODEL,
        audio_urls=[url], prompt='transcribe')
    assert payload['input']['messages'][0]['content'] == [{'audio':url}, {'text':'transcribe'}]


def test_call_video_url_model_requires_url():
    with pytest.raises(RuntimeError, match='video URL is empty'):
        bailian.call_video_url_model('', prompt='describe')
