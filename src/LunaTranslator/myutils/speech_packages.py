"""Bounded discovery of Windows speech model and runtime directories.

The Windows package API can block while package deployment services respond.  MSSR
settings only need a small, deterministic set of likely locations, so discovery
here intentionally avoids NativeUtils.FindPackages and recursive filesystem walks.
"""

from __future__ import annotations

import os
from typing import Iterable, Optional


_MODEL_PREFIX = "MicrosoftWindows.Speech."
_RUNTIME_PACKAGE_PREFIX = "MicrosoftWindows.Client.Core_"
_RUNTIME_DLL = "Microsoft.CognitiveServices.Speech.extension.embedded.sr.dll"


def _abspath(path: str) -> str:
    return os.path.abspath(os.path.expandvars(os.path.expanduser(path)))


def _valid_model(path: str) -> bool:
    return (
        bool(path)
        and os.path.isdir(path)
        and os.path.basename(os.path.normpath(path)).startswith(_MODEL_PREFIX)
        and os.path.isfile(os.path.join(path, "sr.ini"))
    )


def _valid_runtime(path: str, cogdll: str) -> bool:
    return bool(path) and os.path.isdir(path) and os.path.isfile(os.path.join(path, cogdll))


def _unique(paths: Iterable[str]) -> list[str]:
    result = []
    seen = set()
    for path in paths:
        if not path:
            continue
        path = _abspath(path)
        key = os.path.normcase(path)
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def _direct_children(root: str) -> list[str]:
    """Return direct directory children only; permission errors are ignored."""
    try:
        return [entry.path for entry in os.scandir(root) if entry.is_dir()]
    except (OSError, ValueError):
        return []


def _application_root() -> str:
    # myutils/ -> LunaTranslator/. Portable bundles are commonly extracted
    # beside this code, in the process working directory, or under one of the
    # explicitly named folders below.
    return _abspath(os.path.join(os.path.dirname(__file__), os.pardir))


def _portable_roots() -> list[str]:
    code_root = _application_root()
    cwd = _abspath(os.getcwd())
    return _unique(
        [
            cwd,
            os.path.join(cwd, "DirectLiveCaptions"),
            os.path.join(cwd, "files"),
            code_root,
            os.path.dirname(code_root),
            os.path.join(code_root, "DirectLiveCaptions"),
            os.path.join(code_root, "files"),
        ]
    )


def _package_roots() -> list[str]:
    roots = [_application_root(), os.getcwd()]
    windows_dir = os.environ.get("WINDIR", r"C:\Windows")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    local_app_data = os.environ.get("LOCALAPPDATA")
    roots.extend(
        [
            os.path.join(windows_dir, "SystemApps"),
            os.path.join(program_files, "WindowsApps"),
        ]
    )
    if local_app_data:
        roots.append(os.path.join(local_app_data, "Packages"))
    return _unique(roots)


def discover_models(check: Optional[str] = None) -> list[str]:
    """Return installed speech model directories in stable, bounded order.

    ``check`` is tested first so MSSR can preserve the user's selected model.
    Other locations are limited to known package/application roots and one direct
    directory level; no package service call and no recursive walk is performed.
    """
    candidates = []
    if check:
        candidates.append(check)

    roots = _package_roots() + _portable_roots()
    for root in roots:
        for path in _direct_children(root):
            name = os.path.basename(os.path.normpath(path))
            if name.startswith(_MODEL_PREFIX):
                candidates.append(path)

    # Portable bundles may be placed in one of these named folders.  Keep this
    # to one direct level so a malformed bundle cannot trigger a broad walk.
    for root in _portable_roots():
        for folder in (
            "models",
            "speech",
            "Speech",
            "runtime",
            "DirectLiveCaptions",
            "files",
        ):
            candidate_root = os.path.join(root, folder)
            for path in _direct_children(candidate_root):
                if os.path.basename(os.path.normpath(path)).startswith(_MODEL_PREFIX):
                    candidates.append(path)

    return [path for path in _unique(candidates) if _valid_model(path)]


def find_runtime(cogdll: str = _RUNTIME_DLL) -> Optional[str]:
    """Find the speech runtime in known locations without recursive walking."""
    windows_dir = os.environ.get("WINDIR", r"C:\Windows")
    system_apps = os.path.join(windows_dir, "SystemApps")
    app_root = _application_root()

    candidates = [
        os.path.join(
            system_apps,
            "MicrosoftWindows.Client.Core_cw5n1h2txyewy",
            "LiveCaptions",
        ),
        os.path.join(app_root, "LiveCaptions"),
        os.path.join(app_root, "runtime"),
        os.path.join(app_root, "Runtime"),
        os.path.join(app_root, "DirectLiveCaptions"),
        app_root,
    ]

    # DirectLiveCaptions.zip is expected to be extracted manually beside the
    # application. Probe its named roots and their known LiveCaptions child,
    # plus the conventional files directory, without walking recursively.
    for root in _portable_roots():
        candidates.extend(
            [
                root,
                os.path.join(root, "LiveCaptions"),
                os.path.join(root, "DirectLiveCaptions"),
                os.path.join(root, "DirectLiveCaptions", "LiveCaptions"),
                os.path.join(root, "files"),
                os.path.join(root, "files", "LiveCaptions"),
            ]
        )

    # The system package name is versioned on some Windows builds. Inspect
    # only direct package children, then their known LiveCaptions child.
    for package in _direct_children(system_apps):
        if os.path.basename(os.path.normpath(package)).startswith(_RUNTIME_PACKAGE_PREFIX):
            candidates.append(os.path.join(package, "LiveCaptions"))

    # A portable runtime may be a direct child of any known portable root.
    for root in _portable_roots():
        for child in _direct_children(root):
            candidates.append(child)
            candidates.append(os.path.join(child, "LiveCaptions"))

    for candidate in _unique(candidates):
        if _valid_runtime(candidate, cogdll):
            return candidate
    return None


__all__ = ["discover_models", "find_runtime"]
