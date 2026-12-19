# 方案 A：Widget 设置 + 独立的 Qt 早报进程

安装平台专用 ZIP，启用 **Umeko Morning**，打开其设置页，点 **打开今日早报 ↗**。
正文用现有 `MorningReader.qml` 在独立原生 Qt 窗口里显示，不跳浏览器，
不需要改 Umeko App，也不会在通用 Widget 面板内显示整份早报。
应用级 Widget Worker 负责时间表、刊物归档、占卜状态；阅读器只通过
Worker 创建的本用户私有暂存目录调用限定的方法，不直接读用户配置或会话。
关闭设置不会关闭早报；停用 Widget 会关闭 Worker 和独立早报窗口。

本版本的启动清单只允许软件包内的固定可执行文件。不调用开发机 Python、
终端或用户输入的命令；每个平台只加载匹配 OS/架构的正式二进制。
未携带或当前平台不匹配时，设置页不会显示开窗按钮。
原文链接仍经系统打开浏览器。依赖数据入口尚未落地时，昨日回顾、待办和人格点评
不会访问其他应用文件或展示合成结果，桌宠提醒不在本候选范围。

## 构建

每个平台在目标系统和架构上执行。固定 build Python/PyInstaller/Qt 版本，
离线发布可把目标平台 wheel 预先存入内网 wheelhouse。这里用 Python 3.12、
PyInstaller 6.22.3、PySide6 6.10.2。App 的 SDK ZIP 限制为 128 MiB 解压大小/2048 文件，
所以用压缩的单文件 helper，且仅收集本阅读器依赖的 QML 模块，控件使用 Basic 样式。

```sh
python developer/build_native.py build/morning-reader --target linux-x64
python developer/build_widget.py build/installed-shape --platform linux-x64 \
  --native-reader build/morning-reader/dist/morning-reader --zip build/umeko-morning-linux-x64.zip
```

Windows 文件后缀是 `.exe`。可靠分发应在对应的 CI/最低支持平台构建并实测；
Linux 构建平台的 glibc/系统图形库仍有基线要求，不能把开发机包当成通用 Linux 安装包。
单文件运行时需要可执行的本用户临时目录；若公司环境禁用该行为，A 会受影响，
不能放宽企业安全策略，改走原生宿主窗口 B 或单独提供符合策略的打包方案。
Windows 签名、macOS 签名与公证、Qt/PySide 许可/对应源码及替换机制需在分发前处理。
本地候选没有签名或公证，不分发未经核验的其他平台程序。

## 回归

```sh
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
  python tests/install_smoke.py /path/to/umeko-desktop build/umeko-morning-linux-x64.zip
```

冒烟只用临时用户目录和合成刊物：走真实 Umeko SDK ZIP 检查、宿主导入和启用、
加载原 Widget 设置 QML、触发其打开按钮、验证独立进程、关闭设置、停用、卸载。
不修改真实配置，也不将离屏测试当成原生 Windows 验收。

开发验收以未经 Morning 改动的 Umeko Desktop `da6eb6940cd`（SDK API v1）为基线。源码树不提交任何构建后的二进制或 ZIP。Windows 应额外检查阅读器打开时直接卸载的情形；通不过不能发布 ZIP。

`python -m unittest -v tests.test_core tests.test_zodiac` 运行出刊、并发设置与牌池纯逻辑测试。

### Windows lifecycle requires the companion generic host fix

The frozen x64 candidate imported, initialized, enabled, and opened the independent
Qt window from the installed Widget's “打开今日早报” button. Its bundled QML
requested and received the synthetic archived edition over the real SDK worker
bridge. Closing the settings surface did not close the reader.

However, stock Umeko Desktop reports success from uninstall even when the
independent reader still has the installed executable mapped. Test output:
“immediate residual native image=True; installation still present after worker
finished=True”; deletion raises WinError 5. Disable followed by immediate uninstall
can hit the same race. The native heartbeat lease handles worker disappearance
separately; it does not make the host's synchronous deletion reliable.
Use the companion **generic Widget uninstall** host change before publishing a
Windows x64 ZIP for real users. The patched host waits for owned Windows Job
descendants and removes package files before reporting success. On WIN-D it passed
direct active uninstall, immediate uninstall after disable, forced worker exit,
and a simulated lock timeout followed by restart and retry. Edition data remained.
On older hosts, the failure above remains; no manifest, Widget method, or SDK
event can delay/acknowledge that uninstaller. This package deliberately does not
execute a copied binary from state storage or modify host files.

星座牌采用已确认的 B 风格插画，无损 WebP 保留原图像素；安装包包含 qml/result-art/ZODIAC-ARTWORK.md 及逐图校验。运势为本地创作文案，不读取生日、不联网，不作真实预测。

可选界面回归：设置 QT_QPA_PLATFORM=offscreen 和 QT_QUICK_BACKEND=software 后，运行 python tests/zodiac_qml_smoke.py <测试截图输出目录>，会实际点击 12 张运势详情。截图不打包。升级宿主后，卸载冒烟可加 --uninstall-active、--kill-worker 或 --retry-cleanup 验证不同路径。

用相同的离屏环境运行 python tests/morning_scrollbars_smoke.py <测试截图输出目录>，检查早报和设置视图的实际悬停、拖动和窄窗口详情。滚动条样式只属于 Morning，不影响宿主或其他 Widget。
