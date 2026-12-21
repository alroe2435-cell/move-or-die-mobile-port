# Android menu video preparation

The Android LÖVE 11.5 video compatibility path uses extracted JPEG frame sequences
for original menu WebM files. The preparation script discovers every `.webm`
under the original menu video directory and creates a sibling `.frames`
directory for each video.

The original WebM and OGG files are retained unchanged. This includes the
original splash videos and the menu background video; no replacement footage
or substitute menu assets are introduced.

Regression coverage lives in
`tests/test_prepare_android_splash_video.py`. The source-only validation
workflow is `.github/workflows/test_android_menu_video_prep.yml`.

Runtime validation is still required: successful frame extraction and a
successful APK build do not by themselves prove that the splash, loading
transition, menu background, or audio render correctly on an Android device.
