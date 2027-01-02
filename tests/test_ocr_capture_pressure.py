"""Capture-local RapidOCR reuse with hard limits and explicit release."""
from unittest.mock import Mock
import threading
import pytest
import native_worker_client as native
import ocr_worker


@pytest.mark.parametrize('flag', ['screen_line', 'arabic_line', 'arabic_word'])
def test_temporary_retention_requires_intermediate_capture(monkeypatch, flag):
    monkeypatch.setattr(ocr_worker.sys, 'platform', 'win32')
    request = {'action': 'recognize', 'engine': 'rapidocr', 'images': [{}], flag: True}
    message = {'selection': True}
    def pressure(*, critical=False):
        return not critical

    def decide(r=request, m=message, mem=110*1024**2, p=pressure):
        return ocr_worker._retention(r, m, mem, p)

    assert decide() == (True, True)
    assert decide(p=lambda: False) == (True, False)
    assert decide(p=lambda **k: True) == (False, False)
    for memory in (None, 384*1024**2+1):
        assert decide(mem=memory) == (False, False)
    for invalid in ({'action': 'prepare'}, {'engine': 'easyocr'}, {'images': []}, {flag: False}):
        assert decide({**request, **invalid}) == (False, False)
    for invalid in ({}, {'selection': 1}, {'selection': False}):
        assert decide(m=invalid) == (False, False)
    monkeypatch.setattr(ocr_worker.sys, 'platform', 'darwin')
    assert decide() == (False, False)


def test_temporary_capture_released_on_error():
    client = native.NativeWorkerClient()
    with pytest.raises(native.WorkerCancelled):
        with client.selection():
            client._temporary_owner = client._selection.owner
            raise native.WorkerCancelled()
    assert client._temporary_owner is None
    assert client._selection.owner is None


def test_leaving_a_capture_cannot_stop_another_request():
    client = native.NativeWorkerClient()
    client._stop = Mock()
    with client.selection():
        client._temporary_owner = object()
    with client.selection():
        client._temporary_owner = client._selection.owner
        client._lock.acquire()
    client._lock.release()
    client._stop.assert_not_called()


def test_selection_owner_is_thread_local():
    client = native.NativeWorkerClient()
    owners = []
    with client.selection():
        owner = client._selection.owner
        def other():
            owners.append(getattr(client._selection, 'owner', None))
            with client.selection():
                owners.append(client._selection.owner)
        thread = threading.Thread(target=other)
        thread.start()
        thread.join(timeout=3)
        assert not thread.is_alive()
        assert client._selection.owner is owner
    assert owners[0] is None and owners[1] is not owner
