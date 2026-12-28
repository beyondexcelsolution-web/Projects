# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_data_files

extra_datas = [
    ('templates', 'templates'),
    ('app_icon.ico', '.'),
]
if os.path.isdir('static'):
    extra_datas.append(('static', 'static'))
extra_datas += collect_data_files('certifi')

a = Analysis(
    ['launcher.py'],
    pathex=[],
    binaries=[],
    datas=extra_datas,
    hiddenimports=[
        'openpyxl',
        'reportlab',
        'reportlab.lib',
        'reportlab.platypus',
        'jinja2',
        'sqlite3',
        'certifi',
        'version',
        'updater',
        'license_manager',
        'costing_engine',
        'exports',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'pandas', 'scipy', 'matplotlib'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='RigidPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['app_icon.ico'],
    version='version_info.txt',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='RigidPro',
)
