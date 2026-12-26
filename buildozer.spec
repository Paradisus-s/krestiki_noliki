[app]
title = Крестики-нолики
package.name = neonxo
package.domain = org.neonxo
source.dir = .
source.include_exts = py,png,wav,kv
source.exclude_dirs = .git,.github,.buildozer,.gradle,.venv,bin,__pycache__
version = 1.0.0

requirements = python3==3.10.10,kivy==2.3.0

orientation = portrait
fullscreen = 0
icon.filename = icon.png
presplash.filename = presplash.png
presplash.color = #0A0722

[buildozer]
log_level = 2
warn_on_root = 1

[app:android]
android.api = 34
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = True
android.release_artifact = apk