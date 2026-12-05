# 红果模块提取、构建与更新

## 工作原理

红果是运行在 Go 核心中的 JavaScript 站源，模块由 `manifest.json` 和 `main.js` 组成，不需要单独编译 JavaScript。主仓库不携带模块源码；官方 CI 从 `guoapp-modules/hongguo` 拉取模块，访问该仓库可能需要权限。

官方 iOS 安装包把模块作为 Go `embed.FS` 数据静态链接进 `Runner`。提取工具根据 Mach-O 数据段、Go 嵌入文件名和文件长度读取原始字节，不通过截断字符串猜测脚本结尾，也不修改脚本内容。这是读取安装包中的嵌入资源，不涉及解密 DRM 视频。

目前工具支持 64 位小端 Mach-O、包含 arm64 的通用 Mach-O，以及本次安装包使用的链式指针表示。以后若作者改变打包方式、加密资源或升级模块 API，工具可能需要适配；找不到唯一文件时会停止，不生成猜测的实现。

## 已保存的本地资源

本次来源为 `guoapp-2.0.6+118-ios-unsigned`，模块为红果 `1.0.9`、API `1`。

```text
bundled-modules/hongguo/
  manifest.json
  main.js
  extraction.json
  hongguo-1.0.9.zip
```

`extraction.json` 记录应用版本、构建号、来源文件名、可执行文件 SHA-256、两个模块文件的偏移、长度和 SHA-256。哈希用于追踪和复核本地提取结果，不代表官方签名验证。

模块文件和安装 zip 保留在项目目录，无需保留临时解压目录，也无需每次构建重新提取。`bundled-modules/` 沿用仓库的忽略规则，不会自动进入 Git；备份项目或迁移电脑时必须同时备份此目录。提交到 Git 的工具和文档无法代替这份本地资源。

`native/core/bundled/` 是构建暂存目录，会被构建脚本清空重建，不应把唯一一份模块放在这里。

## 从官方安装包提取

在项目根目录执行，只依赖 Python 3.10+ 标准库：

```sh
python3 scripts/extract_bundled_module.py /path/to/official.ipa
```

也接受解压目录（内含 `Payload`）、`Runner.app` 或 `Runner` 可执行文件：

```sh
python3 scripts/extract_bundled_module.py /path/to/unpacked_ipa
python3 scripts/extract_bundled_module.py /path/to/Payload/Runner.app
```

默认输出到 `bundled-modules/hongguo/`，同时生成可在应用「我的 › 模块 › 手动」导入的 zip，压缩包根目录直接包含 `manifest.json` 和 `main.js`。提取时不会执行包内程序。

相同内容可重复执行；若目录中已有不同的模块内容，工具会拒绝覆盖。新安装包先提取到新目录，以便对照版本和保留可回退的旧模块：

```sh
python3 scripts/extract_bundled_module.py /path/to/new.ipa \
  --output bundled-modules/hongguo_next
node --check bundled-modules/hongguo_next/main.js
```

`node --check` 为可选语法检查，需要 Node.js；运行时兼容性还应通过 Go 核心和实机验证。不要仅通过修改清单版本号冒充更新。

## 本地构建

没有显式指定模块时，构建脚本默认读取 `bundled-modules/hongguo/`。模块不存在或文件不齐会在清理暂存目录、编译核心之前报错，避免生成缺少红果的安装包。

```sh
python3 scripts/build_ios.py --core-only
flutter run -d <设备ID>
```

iOS 核心需要 macOS、完整 Xcode 和 Go。若要支持模拟器，增加 `--simulator`。重建静态核心后需要停止应用并重新构建、安装，Flutter 热重载不会替换原生核心。

完整 iOS 出包继续使用项目原有流程：

```sh
python3 scripts/build_ios.py
```

Android 同样默认使用本地红果模块：

```sh
python3 scripts/build_android.py --abi arm64-v8a
```

需要使用新目录时可显式指定；Android 完整构建通过环境变量传入：

```sh
python3 scripts/build_ios.py --core-only --bundle bundled-modules/hongguo_next
BUNDLED_MODULES=bundled-modules/hongguo_next python3 scripts/build_android.py --abi arm64-v8a
```

显式模块配置优先于默认目录，仍须包含红果，不能同时指定两份标识均为 `hongguo` 的模块。CI 原有 `BUNDLED_MODULES` 配置继续有效。

## 后续更新

1. 获取可信来源的新官方 IPA，提取到独立目录，查看清单中的模块版本；应用版本更新不等于模块版本更新。
2. 保留旧模块目录，运行语法检查，用新模块重建核心；也可将生成的 zip 直接在手机模块管理中安装。
3. 实机检查红果是否出现、分类和搜索是否返回内容、详情是否有分集、视频能否播放和切集。验证通过后，将默认 `bundled-modules/hongguo/` 更新为新目录中的文件，并备份旧目录。

启动时会自动安装内置模块；设备上已有更高版本时保留更高版本。用户主动卸载过内置红果时，卸载标记会阻止启动恢复，需要进入模块管理的「内置」页重新安装，或使用提取出的 zip 手动安装，无需清空整个应用数据。

模块本身支持独立更新，但应用内静默云更新还依赖构建时配置的 `MODULE_UPDATE_URL`（或 `UPDATE_SERVER_URL`）和 `MODULE_UPDATE_PUBLIC_KEY`。本次只恢复模块资源，不复制官方更新配置，不保证本地构建会自动获取作者的后续更新；没有云更新配置时，可继续从新 IPA 提取或导入作者提供的新模块 zip。

## 验证命令

```sh
python3 -m unittest discover -s scripts -p 'test_ipa_modules.py' -v
node --check bundled-modules/hongguo/main.js
cd native
go test ./core -run 'TestBundledModules|TestNewerModuleVersion|TestExampleModule'
```

提取工具检查文件边界、UTF-8、清单格式、模块标识与 API。最终可用性受红果接口、网络、设备注册和播放器影响，必须以目标手机的播放结果为准。

## 本次验证记录

2026-12-05，使用上述 IPA 提取的红果 `1.0.9`：

- JavaScript 通过 `node --check`；提取与构建路径的 7 项 Python 测试通过；Go 内置模块安装、版本比较、示例模块相关测试通过。
- iOS 真机架构核心重建成功，已按完整文件内容确认 `manifest.json` 和 `main.js` 均嵌入 `DuanjuCore.xcframework`。
- `flutter build ios --debug --no-codesign --no-pub` 构建成功，产物为 `build/ios/iphoneos/Runner.app`；两份模块文件均确认嵌入调试包的 `Runner.debug.dylib`。这是未签名调试包，需通过原有 Xcode / Flutter 真机签名流程安装。
- 在本机使用同一 Go 核心和提取模块、独立应用数据目录执行联网检查：启动识别红果，返回 173 个分类、136 条剧目；抽查剧目「85 年的新日子，我带闺女自强奋斗」返回 80 个分集。
- 首集解析成功，经核心播放代理读取媒体返回 HTTP 206，并成功读取 512 字节。这验证了接口与取流链路，不代表已在手机播放器完成观看。

用户已于 2026-12-05 完成手机端实机测试，确认红果可以正常播放。
