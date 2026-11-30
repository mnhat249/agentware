# PyInstaller spec for Agentware (one-folder build, no UPX).
# Run: pyinstaller --noconfirm --clean packaging/agentware.spec
import importlib.util
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = os.path.abspath(SPECPATH)  # noqa: F821 - provided by PyInstaller
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")

datas = collect_data_files("agentware", includes=["**/*.sql", "**/*.toml", "**/*.txt"])
datas += collect_data_files("agentware.ui", includes=["static/**/*"])
for pkg in ("trafilatura", "justext", "tzdata", "certifi", "courlan", "htmldate", "dateparser"):
    if importlib.util.find_spec(pkg) is not None:
        datas += collect_data_files(pkg)

hiddenimports = ["keyring.backends.Windows"]
hiddenimports += collect_submodules("agentware")
if importlib.util.find_spec("keyring") is not None:
    datas += copy_metadata("keyring")
    hiddenimports += collect_submodules("keyring.backends")
if importlib.util.find_spec("windows_toasts") is not None:
    hiddenimports.append("windows_toasts")

a = Analysis(  # noqa: F821
    [os.path.join(HERE, "entry.py")],
    pathex=[SRC],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["fastembed", "onnxruntime", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="agentware",
    console=True,
    upx=False,
    debug=False,
    strip=False,
)
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="agentware",
)
