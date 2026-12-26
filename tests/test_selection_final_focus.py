"""Foreground and control transitions, entirely in-memory fixtures."""
from types import SimpleNamespace
import pytest
import main, windows_selection as win, clipboard_formats
from test_companion_selection_target import capture, SelectionRequest
from selection_test_support import editable_editor

@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(clipboard_formats,'application_clipboard_formats',lambda:None)
    monkeypatch.setattr(win,'read_windows_selected_text',lambda:'')

@pytest.mark.parametrize("transition",["grid-to-input","grid-to-grid","grid-to-app","input-to-input"])
def test_source_changed_during_modifier_wait(capture,monkeypatch,transition):
    def control(kind,num):
        return SimpleNamespace(
            CurrentIsPassword=False,CurrentHasKeyboardFocus=True,CurrentIsEnabled=True,
            CurrentProcessId=77,CurrentControlType=kind,CurrentName='A cell value',
            GetCurrentPattern=lambda attr:SimpleNamespace(
                QueryInterface=lambda _:SimpleNamespace(CurrentIsReadOnly=False))
                if kind==50004 and attr==10002 else None, GetRuntimeId=lambda:(42,num))
    owner=SelectionRequest()
    initial=control(50004 if transition.startswith('input') else 50029,10)
    capture.active=initial
    automation=SimpleNamespace(GetFocusedElement=lambda:capture.active,CompareElements=lambda a,b:a is b)
    client=SimpleNamespace(GetModule=lambda _:SimpleNamespace(CUIAutomation=1,IUIAutomation=2,
                                                           IUIAutomationValuePattern=3),
                           CreateObject=lambda *args,**kw:automation)
    monkeypatch.setattr(win,'_foreground_process',lambda hwnd:77 if hwnd==capture.foreground else 0)
    monkeypatch.setattr(main,'_windows_edit_target',lambda hwnd:win._read_initialized_edit_target(client,hwnd,77))
    monkeypatch.setattr(win,'read_windows_selected_text',lambda:win._read_initialized_selection(client))
    def release():
        if transition.endswith('input'):
            capture.active=control(50004,11)
        if transition.endswith('app'):
            capture.foreground=99
        return True
    monkeypatch.setattr(win,'wait_for_modifier_release',release)
    owner.launch_translate_selection(expected_target=42)
    if transition=='grid-to-grid':
        capture.copy_shortcut.assert_called_once()
        capture.provider.assert_called_once()
    else:
        capture.copy_shortcut.assert_not_called()
        capture.provider.assert_not_called()

@pytest.mark.parametrize("operation",["copy","paste"])
@pytest.mark.parametrize("sequence",[True,False])
@pytest.mark.parametrize("switch",[True,False])
def test_clipboard_check_changes_active_window(capture,monkeypatch,editable_editor,operation,sequence,switch):
    state=SimpleNamespace(armed=False,keys=[],changed=False)
    def editor(hwnd):
        if ((operation=='paste' and capture.clipboard.text=='Translation') or
              (operation=='copy' and capture.clipboard.text.startswith('__CLICKNTRANSLATE_SELECTION_'))):
            state.armed=True
        return editable_editor(hwnd) if capture.foreground==hwnd else None
    def maybe_switch():
        if state.armed and switch:
            capture.foreground=99
            state.changed=True
    def read():
        maybe_switch()
        return capture.clipboard.text
    def generation():
        if not sequence:
            return None
        maybe_switch()
        return capture.clipboard.sequence
    def record_copy():
        state.keys.append((capture.foreground,'C'))
        capture.clipboard.copy('Source selection')
    monkeypatch.setattr(main,'_windows_edit_target',editor)
    monkeypatch.setattr(main,'_clipboard_sequence_number',generation)
    capture.copy_shortcut.side_effect=record_copy
    capture.read.side_effect=read
    monkeypatch.setattr(main,'simulate_paste',lambda:state.keys.append((capture.foreground,'V')))
    result=main.replace_selected_text_in_foreground('Source selection','Translation',42)
    assert state.changed==switch
    assert all(hwnd==42 for hwnd,_ in state.keys), (state.keys,result)
    assert result[0]==(not switch)
