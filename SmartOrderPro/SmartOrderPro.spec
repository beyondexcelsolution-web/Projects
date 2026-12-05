# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

added_files = [
    ('app/static', 'app/static'),
    ('ORDERS SHEET.xlsx', '.'),
    ('app_icon.ico', '.'),
    ('version.json', '.'),
] + collect_data_files('certifi')

hidden = (
    collect_submodules('uvicorn')
    + collect_submodules('fastapi')
    + collect_submodules('starlette')
    + [
        'requests',
        'version',
        'pydantic',
        'pydantic_core',
        'anyio',
        'anyio._backends._asyncio',
        'h11',
        'sqlite3',
        'openpyxl',
        'openpyxl.cell._writer',
        'reportlab',
        'reportlab.graphics',
        'reportlab.platypus',
        'reportlab.lib',
        'reportlab.pdfbase',
        'reportlab.pdfbase._fontdata_enc_winansi',
        'reportlab.pdfbase._fontdata_widths_helvetica',
        'pystray',
        'pystray._win32',
        'PIL',
        'PIL.Image',
        'certifi',
        'multipart',
        'python_multipart',
        'app',
        'app.main',
        'app.database',
        'app.excel_importer',
        'app.smart_decider',
        'app.exports',
        'app.backup_manager',
        'app.updater',
        'app.trial_manager',
        'app.version',
    ]
)

a = Analysis(
    ['desktop_launcher.py'],
    pathex=[],
    binaries=[],
    datas=added_files,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'playwright', 'edge_tts', 'imageio_ffmpeg',
        'matplotlib', 'gevent', 'scipy', 'numpy',
        'tensorflow', 'keras', 'xgboost', 'sklearn',
        'jedi', 'IPython', 'tkinter', '_tkinter', 'pytest',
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
    name='SmartOrderPro',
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
    name='SmartOrderPro',
)
