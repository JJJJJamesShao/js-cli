# 技术路线与原始资料

核验日期：2026-11-09。以下是选型起点，不是永远有效的兼容保证。采用前重新查项目实际版本、依赖、支持表、维护情况和许可证；引用能支持具体判断的段落，不凭 stars 或 Reddit 个案判定能力。

| 路线 | 可保留什么 | 主要代价/适用条件 | 原始资料 |
| --- | --- | --- | --- |
| Kotlin/Compose 原生重实现 | 资源、服务协议、业务语义和设计规格 | SwiftUI/UIKit UI 重写；已有原生 Android 或细节控制要求高时优先评估 | [JetBrains 原生/共享路线比较](https://kotlinlang.org/docs/multiplatform/build-ios-android-app.html) |
| KMP 共享逻辑、两端原生 UI | 改写/提取为 Kotlin 的业务逻辑 | 不是 Swift 自动转 Kotlin；涉及双端架构与互操作 | [共享逻辑入门](https://kotlinlang.org/docs/multiplatform/multiplatform-create-first-app.html) |
| Swift 核心 + Android UI | 能在 Android 编译的 Swift 包/计算逻辑 | Apple 专用框架、桥接、UI 和构建链需核验 | [Swift Android 官方入门](https://www.swift.org/documentation/articles/swift-sdk-for-android-getting-started.html)、[Swift Java](https://github.com/swiftlang/swift-java) |
| Skip Lite / Fuse | 其支持范围内的 Swift/SwiftUI | 兼容层/平台分支和双端验证，适合 SwiftUI 占比高的候选项目 | [Skip FAQ](https://skip.dev/docs/faq/)、[SkipUI 支持表](https://skip.dev/docs/modules/skip-ui/) |

[Swift 6.3 发布说明](https://www.swift.org/blog/swift-6.3-released/)确认 2026-03-24 已带官方 Android SDK。不能把早期只有预览的结论固定进技能，也不能由 SDK 发布推断 UIKit/SwiftUI 已支持 Android。

Skip Lite 转译 Kotlin；Fuse 使用原生 Swift 与 Android 桥接。维护者支持表明确有 SwiftUI 覆盖限制，UIKit views 和自定义 Animatables/Transitions 有限制，部分 spring 效果采用不同实现。路线研究需逐个核工程所用 API，并用最复杂页面做试点；不能据此承诺整 App 自动等价。

## Android 重建参考

- [Google 官方 Compose samples](https://github.com/android/compose-samples)：Jetchat 的输入/状态、Jetsnack 的自定义设计与动画、Reply 的自适应布局可研究实现方式；不是用户 App 的替代设计。复用代码须保许可。
- [Compose 动画](https://developer.android.com/develop/ui/compose/animation/quick-guide)：页面 enter/exit、内容与属性动画。示例参数不是 iOS 默认参数。
- [自定义 Dialog](https://developer.android.com/develop/ui/compose/components/dialog)：可自定内容、尺寸与形状；默认 AlertDialog 外观不自动满足品牌 UI。
- [Predictive Back](https://developer.android.com/develop/ui/compose/system/predictive-back)：系统返回与可取消交互进度需纳入导航方案。
- [Insets/IME](https://developer.android.com/develop/ui/compose/system/insets-ui)：内容遮挡、系统 bars 和键盘动画按目标布局处理。
- [Apple SF Symbols 指南](https://developer.apple.com/design/human-interface-guidelines/sf-symbols)：识别源图标体系；资源可导出不等于已取得 Android 分发许可，采用前读对应资源的实际许可。

GitHub 优先读维护者仓库/文档、源码与相关 issue，区分公开宣称和可重复结果。Reddit 可寻找手势、字体、导航、依赖等问题线索，再回原文档或维护者复现核验；社区意见只标为经验，不作兼容保证。没有相关社区证据时无需为满足形式硬找帖子。
