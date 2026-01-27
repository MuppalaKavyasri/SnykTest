# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_submodules

# Existing and new hidden imports
hiddenimports=[]

hiddenimports += collect_submodules('httpx')
hiddenimports += collect_submodules('httpx._transports')
hiddenimports += collect_submodules('httpx._transports.default')
hiddenimports += collect_submodules('httpx._auth')
hiddenimports += collect_submodules('httpx._client')
hiddenimports += collect_submodules('httpx._config')
hiddenimports += collect_submodules('httpx._exceptions')
hiddenimports += collect_submodules('httpx._models')
hiddenimports += collect_submodules('httpx._utils')

# Add all submodules from azure.ai.inference
hiddenimports += collect_submodules('azure.ai.inference')

hiddenimports += collect_submodules('openai')

block_cipher = None

a = Analysis(['Service.py'],
             pathex=['/usr/local/tomcat/DMAP_Backend'],
             binaries=[],
             datas=[],
             hiddenimports=hiddenimports,
             hookspath=[],
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)

pyz = PYZ(a.pure, a.zipped_data,cipher=block_cipher)

exe = EXE(pyz,
          a.scripts,
          [],
          exclude_binaries=True,
          name='Service',
          debug=False,
          bootloader_ignore_signals=False,
          strip=False,
          upx=True,
          console=True )

coll = COLLECT(exe,
               a.binaries,
               a.zipfiles,
               a.datas,
               strip=False,
               upx=True,
               upx_exclude=[],
               name='Service')