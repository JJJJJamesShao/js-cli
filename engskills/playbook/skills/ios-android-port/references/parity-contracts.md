# 源码拆解与两端对齐

按当前任务读取相关段落。这些是移植时需要还原的信息，不是每轮新增一套验收框架。

## UI 与交互

从 App/Scene、SwiftUI NavigationStack/TabView/sheet，或 UIKit root/present/push/child controller 追踪；同时检查条件路由、deep link、通知入口和 UIKit/SwiftUI 混合包装。确认运行变体，不把 preview、测试 fixture 或未引用旧页面算作正常产品。

页面不只是一张图。对每个有效状态记录：

| 范围 | 源工程需提取 | Android 对齐重点 |
| --- | --- | --- |
| 页面壳 | 标题/返回/关闭、固定区、Tab/菜单、内容最大宽、滚动起点 | 层级、固定与滚动边界、选中态、系统 bars/insets |
| 字段 | 原始输入、格式、校验、提交时机、焦点/键盘 | null/空/0、Unicode/金额精度、IME action、焦点恢复 |
| 弹层 | alert/确认/menu/popover/sheet/full-screen、嵌套层级 | 遮罩、可点外部、Back/下拉、拖动区域、焦点、独立取消 |
| 反馈 | loading/empty/error/disabled/unknown、重试入口 | 原文与可操作性、失败保留、实际提交状态，不伪造成功 |
| 可访问性 | 阅读顺序、标签、字号、深浅色、减弱动效 | TalkBack、触控范围、文字换行与容器可达性 |

用一行描述一条行为：`来源页面/状态 → 动作 → 守卫 → 目标/参数 → 副作用 → 返回/取消后的状态`。保留不同含义的 Back、Close、Cancel，不因 Android 有统一系统 Back 而合并产品行为。若源产品有 Tab，核查各 Tab 独立栈、重选、badge 与未保存输入。

导航状态与动画状态分开设计：手势取消不应提前 pop、取消提交或丢输入；动画结束回调不应成为业务提交的唯一依据。快速连点、手势被中断、后台、旋转/重建及迟到响应按实际风险检查。

示例：`Profile 编辑 → 取消 → 放弃本页未提交输入 → 回到原详情；保存成功 → 详情显示新版本`。这只是建模格式，真实保留/丢弃规则取用户工程，不能套用示例。

## 动效与特效

每个效果记录触发状态、对象/层级、起止值、坐标系、方向、时长/延迟、easing 或 spring 参数、遮罩/阴影/blur、交互进度、取消/回弹、完成状态和 reduced-motion 行为。从 withAnimation、transition、matchedGeometryEffect、UIKit animator/CoreAnimation 和手势代码查参数；录像补充实际组合效果。

先区分由 App 绘制的品牌效果和 OS 合成效果。可用 Compose transition/Animatable/Canvas、自定义布局、shader 或平台桥接重建，具体 API 按已固定版本核文档；不预设所有效果都该换成 Lottie。若使用 Lottie/Rive，核源文件、字体、蒙版/混合/表达式支持和目标运行库，不能只验证第一帧。

滑入/退出需核方向和下层页面是否移动、遮罩渐变、z-order、顶部圆角、手势取消及 Android predictive Back；sheet 需核展开高度、键盘时高度、嵌套、外部点击和拖关区域。OS 特效不能复制时给出替代原型、可见差异和待确认项，而非直接删除。

pt、dp、sp 与物理像素不作简单等号。先还原内容坐标、比例、字体指标与约束，再在目标逻辑宽度验证。系统键盘/权限弹窗无需伪装 iOS 外观，但必须保留操作结果和返回链。

## HTTP、流与业务状态

从 iOS service/adapter 及真实调用者出发，逐操作与当前服务契约交叉核对：

- URL/环境、method/path/query、headers、认证/刷新/匿名创建条件、TLS/redirect/cookie 语义。
- DTO wire 类型、缺省/省略/null/空/0、枚举未知值、数字精度、日期/时区、Unicode 边界、完整替换与 patch。
- 响应状态/错误码、用户可见错误、字段校验、读取失败与空集合的区别。
- 分页游标、过滤/排序、重复页/加载更多、版本/CAS/ETag、幂等键、重复点击。
- 上传/download 的 MIME、文件名、边界、大小、部分成功、SHA、临时授权、原件存储/导出和清理。
- SSE/WebSocket 的 framing、UTF-8 跨块、事件顺序、序号、正式提交边界、EOF、断线/取消、已提交正文和追问等后续事件。
- 超时/取消后结果未知：核原请求 ID/回执的只读恢复，不能把传输失败当确定未提交再重放。沿项目真实能力设计，不凭空创造幂等支持。
- 结果与身份、页面场景、字段修订和请求代际的绑定；旧结果不能覆盖新编辑或另一客户。

OpenAPI 代码生成可帮助 DTO/客户端，但不证明上述语义、流式解析或 UI 行为一致。脱敏样例/契约测试验证线协议，实际服务集成另报告；调研时不自动创建身份或写业务数据。

## 系统 API 与第三方能力

仅对工程实际使用项建立映射：Keychain→Android 安全存储、Photos/Files→Photo Picker/SAF、分享/预览、相机/麦克风/语音、推送、后台工作、定位/蓝牙、支付/订阅、biometric、Universal Links/App Links、WebView、数据库/缓存、剪贴板、haptics 等。箭头仅表示能力对应方向，不表示调用或安全语义等价。

逐项记录权限申请时机、拒绝/永久拒绝、版本差异、取消回调、后台限制、SDK Android 支持、账号与后台配置、真实设备要求。APNs、StoreKit、iCloud 等无法仅靠 Kotlin 翻译复用，应明确 Android 服务和后端配套需求；需要用户提供配置时只阻塞对应能力。

## 素材与设计值

检查 Assets.xcassets/Contents.json、bundle resources、字体登记、本地化、代码生成图形和远端资源引用。记录原路径/逻辑名、实际消费者/状态、light/dark/scale/locale、颜色空间、裁剪/九宫格、tint/模板语义与目标路径。

PNG/WebP/JPEG 等能直接复用时比较字节 SHA；PDF/SVG/vector、HEIC、字体、动画转换后保留原件 SHA 和转换记录，再核渲染。哈希相同仅证明字节；哈希不同也不自动代表视觉失败。没有引用证据的文件先列候选，不认定为必移植或缺失。

字体替换要核字重、行高、基线、中文回退及布局变化；品牌文字图片不得任意换为系统文本。授权不清的图标/字体单独记录，使用合法替代并保留差异，不复制第三方 App 的 UI 资源充数。
