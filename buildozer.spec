[app]
title = Flappy VDTG
package.name = flappyvdtg
package.domain = com.vdtg
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf
source.include_patterns = assets/*
version = 1.0.0
requirements = python3,pygame,sdl2,sdl2_image,sdl2_mixer,sdl2_ttf
orientation = portrait
fullscreen = 1
android.permissions =
android.api = 34
android.minapi = 21
android.archs = arm64-v8a,armeabi-v7a
icon.filename = %(source.dir)s/assets/mascot_merch.png
presplash.filename = %(source.dir)s/assets/vdtg_logo.png

[buildozer]
log_level = 2
warn_on_root = 1
