``` 개요 ```
PySide6 를 사용한
MP4 플레이어

꼭 필요한 기능만 있음.
.mp4", ".m4v", ".mkv", ".avi", ".mov", ".wmv", ".webm" 정상 재생 확인 AAC는 지원, ALAC는 아직 미지원.

```의존성 설치```
pip install "PySide6>=6.6"

``` 실행```
py mp4player.py

```저작권```
MP4 플레이어
Copyright (c) 2026 [박범준 lotus031315@gmail.com]. All rights reserved.

This software uses the following third-party components.

1) Qt for Python (PySide6, Shiboken6)
   Copyright (c) The Qt Company Ltd. and other contributors
   License: GNU Lesser General Public License v3.0 (LGPL-3.0)
   https://doc.qt.io/qtforpython-6/

2) Qt 6 (QtCore, QtGui, QtWidgets, QtMultimedia, QtMultimediaWidgets)
   Copyright (c) The Qt Company Ltd. and other contributors
   License: GNU Lesser General Public License v3.0 (LGPL-3.0)
   https://www.qt.io/

3) FFmpeg libraries (libavcodec, libavformat, libavutil, etc.),
   bundled with Qt Multimedia
   Copyright (c) the FFmpeg developers
   License: GNU Lesser General Public License v2.1 or later (LGPL-2.1+)
   https://ffmpeg.org/

Qt and FFmpeg are the property of their respective owners.
The full license texts are included in the "licenses" folder:
  - LGPL-3.0:  https://www.gnu.org/licenses/lgpl-3.0.html
  - LGPL-2.1:  https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html
These libraries are used as separate, replaceable DLLs; you may replace
them with your own modified versions.


