import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
HELPER_PATH = REPO_ROOT / "src" / "LunaTranslator" / "myutils" / "speech_packages.py"


spec = importlib.util.spec_from_file_location("speech_packages_under_test", HELPER_PATH)
speech_packages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(speech_packages)


class SpeechPackageDiscoveryTests(unittest.TestCase):
    def test_extracted_bundle_layout_is_found_without_recursive_walk(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            model = root / "files" / "MicrosoftWindows.Speech.en-US.1_cw5n1h2txyewy"
            model.mkdir(parents=True)
            (model / "sr.ini").write_text("locale-id=1033\n", encoding="utf8")

            runtime = root / "DirectLiveCaptions" / "LiveCaptions"
            runtime.mkdir(parents=True)
            (runtime / speech_packages._RUNTIME_DLL).write_bytes(b"runtime")

            with mock.patch.object(speech_packages, "_application_root", return_value=str(root / "code")), mock.patch.object(
                speech_packages, "_package_roots", return_value=[]
            ), mock.patch.dict(os.environ, {"WINDIR": str(root / "Windows")}, clear=False), mock.patch(
                "os.getcwd", return_value=str(root)
            ):
                models = speech_packages.discover_models()
                found_runtime = speech_packages.find_runtime()

            self.assertEqual(len(models), 1)
            self.assertTrue(os.path.samefile(models[0], model))
            self.assertTrue(os.path.samefile(found_runtime, runtime))

    def test_nested_model_is_not_discovered(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root / "files" / "nested" / "MicrosoftWindows.Speech.ko-KR.1_cw5n1h2txyewy"
            nested.mkdir(parents=True)
            (nested / "sr.ini").write_text("locale-id=1042\n", encoding="utf8")

            with mock.patch.object(speech_packages, "_application_root", return_value=str(root / "code")), mock.patch.object(
                speech_packages, "_package_roots", return_value=[]
            ), mock.patch("os.getcwd", return_value=str(root)):
                self.assertEqual(speech_packages.discover_models(), [])


if __name__ == "__main__":
    unittest.main()
