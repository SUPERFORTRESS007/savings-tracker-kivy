[app]
title = Savings Tracker
package.name = savingstracker
package.domain = org.savingstracker
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
version = 1.0
requirements =  python3==3.11.5,hostpython3==3.11.5,kivy==2.3.0
p4a.branch = v2024.01.21
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/icon.png
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.androidx = True

[buildozer]
log_level = 2
warn_root = 1
