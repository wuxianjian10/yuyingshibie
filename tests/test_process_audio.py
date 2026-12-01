import ast
import importlib.util
import json
import sys
import types
import unittest
import uuid
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src" / "LunaTranslator"
MSSR_PATH = SRC_ROOT / "textio" / "textsource" / "mssr.py"
TRANSLATOR_PATH = SRC_ROOT / "LunaTranslator.py"
TRANSLATOR_UI_PATH = SRC_ROOT / "gui" / "translatorUI.py"
CONFIG_PATH = SRC_ROOT / "defaultconfig" / "config.json"


class FakeBase:
    """Small text-source boundary fake used by the actual mssr module."""

    def __init__(self):
        self.ending = False
        self.uuid = uuid.uuid4()
        self.translations = []
        self.raw_updates = []
        self.init()

    @property
    def isautorunning(self):
        return bool(self._config.get("autorun", True))

    def dispatchtext(self, text, **kwargs):
        if not self.ending and self.isautorunning:
            self.textgetmethod(text, **kwargs)

    def textgetmethod(self, text, **kwargs):
        self.translations.append((text, kwargs))

    def updaterawtext(self, text):
        if not self.ending:
            self.raw_updates.append(text)


class FakeNativeMSSR:
    created = []
    pending_records = []

    def __init__(self, path, source, dll, license_text):
        self.path = path
        self.source = source
        self.license_text = license_text
        self.pid_writes = []
        self.run_calls = []
        self.closed = False
        self.records = list(type(self).pending_records)
        type(self).created.append(self)

    def close(self):
        self.closed = True

    def write_pid(self, pid):
        self.pid_writes.append(pid)

    def runornot(self, run):
        self.run_calls.append(bool(run))

    def read_record(self):
        if self.records:
            return self.records.pop(0)
        raise BrokenPipeError


class FakeLunaSubProcess:
    @staticmethod
    def mssr(path, source, dll, license_text):
        return FakeNativeMSSR(path, source, dll, license_text)


DEFERRED_CALLS = []


def _threader(function):
    """Queue decorated work so tests can drain init/listen independently."""

    def queued(*args, **kwargs):
        DEFERRED_CALLS.append((function, args, kwargs))

    return queued


def _drain_deferred_calls():
    while DEFERRED_CALLS:
        function, args, kwargs = DEFERRED_CALLS.pop(0)
        function(*args, **kwargs)


def _install_dependency_fakes():
    config = {
        "autorun": True,
        "sourcestatus2": {
            "mssr": {
                "path": "",
                "source": "loopback",
                "mode": "direct",
                "processloopback": True,
                "refreshinterval2": 1.5,
                "hidewindow": True,
                "autokill": True,
            }
        },
    }
    base_object = types.SimpleNamespace(
        hwnd=None,
        mssr_target_pid=0,
        messages=[],
        raw_updates=[],
        displayinfomessage=lambda text, kind: base_object.messages.append(
            (text, kind)
        ),
    )

    config_module = types.ModuleType("myutils.config")
    config_module.globalconfig = config
    config_module._TR = lambda text: text

    wrapper_module = types.ModuleType("myutils.wrapper")
    wrapper_module.threader = _threader

    textsourcebase_module = types.ModuleType("textio.textsource.textsourcebase")
    FakeBase._config = config
    textsourcebase_module.basetext = FakeBase

    native_module = types.ModuleType("NativeUtils")
    native_module.running_pids = set()
    native_module.AutoKillProcess = type(
        "AutoKillProcess",
        (),
        {"__init__": lambda self, pidorexe, **kwargs: setattr(self, "pid", pidorexe)},
    )
    native_module.IsProcessRunning = lambda pid: pid in native_module.running_pids
    native_module.GetProcessFileName = lambda pid: "fake-target.exe"
    native_module.GetParentProcessID = lambda pid: 0
    native_module.QueryVersion = lambda path: "test"
    native_module.ListEndpoints = lambda is_input: []
    native_module.WinErrorMessage = lambda code: "fake error"

    windows_module = types.ModuleType("windows")
    windows_module.GetWindowThreadProcessId = lambda hwnd: 0

    gobject_module = types.ModuleType("gobject")
    gobject_module.base = base_object
    gobject_module.runtime_bit_64 = True

    subprocess_module = types.ModuleType("LunaSubProcess")
    subprocess_module.LunaSubProcess = FakeLunaSubProcess

    package_modules = {
        "myutils": types.ModuleType("myutils"),
        "textio": types.ModuleType("textio"),
        "textio.textsource": types.ModuleType("textio.textsource"),
        "myutils.config": config_module,
        "myutils.wrapper": wrapper_module,
        "textio.textsource.textsourcebase": textsourcebase_module,
        "NativeUtils": native_module,
        "windows": windows_module,
        "gobject": gobject_module,
        "LunaSubProcess": subprocess_module,
    }
    for name, module in package_modules.items():
        sys.modules[name] = module
    return config, base_object, native_module


CONFIG, GOBJECT_BASE, NATIVE = _install_dependency_fakes()

spec = importlib.util.spec_from_file_location("mssr_under_test", MSSR_PATH)
mssr_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mssr_module
spec.loader.exec_module(mssr_module)


class ProcessAudioLifecycleTests(unittest.TestCase):
    def setUp(self):
        CONFIG["autorun"] = True
        CONFIG["sourcestatus2"]["mssr"].update(
            {
                "path": "",
                "source": "loopback",
                "mode": "direct",
                "processloopback": True,
            }
        )
        GOBJECT_BASE.hwnd = None
        GOBJECT_BASE.mssr_target_pid = 0
        GOBJECT_BASE.messages.clear()
        NATIVE.running_pids.clear()
        DEFERRED_CALLS.clear()
        FakeNativeMSSR.created.clear()
        FakeNativeMSSR.pending_records = []
        self.model_path = str(REPO_ROOT / "test-model")
        self.patches = [
            mock.patch.object(
                mssr_module.MSSR, "findallmodel", return_value=self.model_path
            ),
            mock.patch.object(
                mssr_module.MSSR, "finddlldirectory", return_value=str(REPO_ROOT)
            ),
            mock.patch.object(
                mssr_module.MSSR,
                "getlocaleandlv",
                return_value=("en-US", "0"),
            ),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patches):
            patcher.stop()
        FakeNativeMSSR.created.clear()
        FakeNativeMSSR.pending_records = []
        NATIVE.running_pids.clear()
        DEFERRED_CALLS.clear()

    def test_process_mode_without_target_does_not_create_capture(self):
        source = mssr_module.mssr()

        self.assertIsNone(source.engine)
        self.assertEqual(source.target_pid, 0)
        self.assertEqual(FakeNativeMSSR.created, [])

    def test_valid_target_creates_real_mssr_and_starts_loopback(self):
        source = mssr_module.mssr()
        NATIVE.running_pids.add(4321)

        source.set_target_pid(4321, hwnd=99)
        _drain_deferred_calls()

        self.assertIsInstance(source.engine, mssr_module.MSSR)
        native = self.assert_created_native()
        self.assertEqual(native.source, "loopback")
        self.assertEqual(native.pid_writes, [4321])
        self.assertEqual(native.run_calls, [True])

    def test_autorun_false_is_retained_when_target_is_selected(self):
        CONFIG["autorun"] = False
        source = mssr_module.mssr()
        NATIVE.running_pids.add(4321)

        source.set_target_pid(4321, hwnd=99)
        _drain_deferred_calls()

        native = self.assert_created_native()
        self.assertFalse(source.isautorunning)
        self.assertEqual(native.run_calls, [False])

    def test_invalid_or_lost_target_stops_existing_capture(self):
        source = mssr_module.mssr()
        NATIVE.running_pids.add(4321)
        source.set_target_pid(4321, hwnd=99)
        _drain_deferred_calls()
        native = self.assert_created_native()

        NATIVE.running_pids.remove(4321)
        source.set_target_pid(4321, hwnd=99)

        self.assertIsNone(source.engine)
        self.assertEqual(source.target_pid, 0)
        self.assertEqual(native.run_calls, [True, False])
        self.assertEqual(len(FakeNativeMSSR.created), 1)

    def test_disabled_process_mode_initializes_global_capture_with_pid_zero(self):
        CONFIG["sourcestatus2"]["mssr"]["processloopback"] = False

        source = mssr_module.mssr()
        _drain_deferred_calls()

        self.assertIsInstance(source.engine, mssr_module.MSSR)
        native = self.assert_created_native()
        self.assertEqual(native.pid_writes[0], 0)
        self.assertEqual(native.run_calls, [True])

    def test_partial_result_only_updates_raw_and_final_dispatches_translation(self):
        FakeNativeMSSR.pending_records = [
            ("result", False, 0, 0, "partial"),
            ("result", True, 0, 0, "final"),
        ]
        NATIVE.running_pids.add(4321)
        source = mssr_module.mssr()
        source.set_target_pid(4321, hwnd=99)
        _drain_deferred_calls()

        self.assertEqual([text for text, _ in source.translations], ["final"])
        self.assertEqual(source.raw_updates, ["partial", "final"])

    def test_switch_target_rebuilds_and_closes_old_session(self):
        source = mssr_module.mssr()
        NATIVE.running_pids.update([4321, 5678])
        source.set_target_pid(4321, hwnd=99)
        _drain_deferred_calls()
        old = FakeNativeMSSR.created[0]
        source.set_target_pid(5678, hwnd=100)
        _drain_deferred_calls()
        self.assertTrue(old.closed)
        self.assertEqual(len(FakeNativeMSSR.created), 2)
        self.assertEqual(FakeNativeMSSR.created[1].pid_writes, [5678])
        self.assertEqual(source.engine.raw, "")

    @staticmethod
    def assert_created_native():
        if len(FakeNativeMSSR.created) != 1:
            raise AssertionError(
                "expected one fake native capture, got "
                + str(len(FakeNativeMSSR.created))
            )
        return FakeNativeMSSR.created[0]


class ToolbarContractTests(unittest.TestCase):
    def test_mssr_toolbar_callbacks_exist_on_baseobject(self):
        tree = ast.parse(TRANSLATOR_PATH.read_text(encoding="utf-8"))
        baseobject = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "BASEOBJECT"
        )
        members = {
            node.name
            for node in baseobject.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.assertTrue(
            {
                "createattachprocess",
                "toggle_mssr_processloopback",
                "set_mssr_processloopback",
            }.issubset(members)
        )

    def test_mssr_toolbar_entries_are_defined_and_in_rank2_defaults(self):
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        toolbutton = config["toolbutton"]
        rank2 = set(toolbutton["rank2"])
        definitions = toolbutton["buttons"]
        for name in ("mssr_process_toggle", "mssr_process_crosshair"):
            self.assertIn(name, rank2)
            self.assertIn(name, definitions)

    def test_toolbar_still_references_the_baseobject_callbacks(self):
        tree = ast.parse(TRANSLATOR_UI_PATH.read_text(encoding="utf-8"))
        source = TRANSLATOR_UI_PATH.read_text(encoding="utf-8")
        self.assertIn("gobject.base.toggle_mssr_processloopback", source)
        self.assertIn("gobject.base.createattachprocess", source)
        self.assertTrue(any(isinstance(node, ast.FunctionDef) and node.name == "create_buttons" for node in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
