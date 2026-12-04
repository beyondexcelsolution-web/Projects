# -*- mode: python ; coding: utf-8 -*-
import os

block_cipher = None

added_files = [
    ('templates', 'templates'),
    ('static', 'static'),
    ('app_icon.ico', '.'),
]

a = Analysis(
    ['desktop_launcher.py'],
    pathex=[],
    binaries=[],
    datas=added_files,
    hiddenimports=[
        'waitress',
        'sqlalchemy',
        'sqlalchemy.sql.default_comparator',
        'sqlalchemy.ext.baked',
        'jinja2',
        'sqlite3',
        'openpyxl',
        'openpyxl.cell._writer',
        'pystray',
        'pystray._win32',
        'PIL',
        'PIL.Image',
        'werkzeug.security',
        'trial_manager',
        'calculations',
        'backup_manager',
        'excel_io',
        'services',
        'routes_extra',
        'models',
        'database',
        'app'
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'playwright', 'edge_tts', 'imageio_ffmpeg',
        'matplotlib', 'gevent', 'scipy', 'numpy',
        'jedi', 'IPython', 'tkinter', '_tkinter', 'pytest'
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PrinterFlexERP',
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
    icon='app_icon.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PrinterFlexERP',
)
