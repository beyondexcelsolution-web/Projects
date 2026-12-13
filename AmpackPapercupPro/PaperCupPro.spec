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
extra_datas += collect_data_files('googleapiclient')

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
        'requests',
        'certifi',
        'tkinter',
        'tkinter.filedialog',
        'version',
        'backup_manager',
        'gdrive_backup',
        'firebase_sync',
        'uuid',
        'updater',
        'trial_manager',
        'google.oauth2.credentials',
        'google.auth.transport.requests',
        'google_auth_oauthlib',
        'google_auth_oauthlib.flow',
        'googleapiclient',
        'googleapiclient.discovery',
        'googleapiclient.http',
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
    name='PaperCupPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['app_icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PaperCupPro',
)
