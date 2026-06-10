# -*- mode: python ; coding: utf-8 -*-
#
# Spec PyInstaller per Mainframe <-> Claude Bridge
# Build:  pyinstaller mainframe_claude_gui.spec
#
# Scelte fatte apposta per ridurre i FALSI POSITIVI degli antivirus/EDR
# (es. SentinelOne):
#   - build "onedir" (cartella) invece di "onefile": un onefile si auto-estrae
#     in %TEMP% a ogni avvio, comportamento che molti EDR segnalano.
#   - UPX disattivato: la compressione UPX e' uno dei trigger piu' comuni di
#     rilevamento euristico.
#   - console=False: e' una GUI, niente finestra nera.
#
# Dopo la build, FIRMA l'eseguibile con un certificato code-signing (vedi BUILD.md):
# e' l'unico modo affidabile per non farlo segnalare.

block_cipher = None

a = Analysis(
    ['mainframe_claude_gui.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='MainframeClaudeBridge',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,              # NON usare UPX: aumenta i falsi positivi
    console=False,          # app GUI
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,              # metti qui 'icona.ico' se vuoi un'icona
    version='version_info.txt' if __import__('os').path.exists('version_info.txt') else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='MainframeClaudeBridge',
)
