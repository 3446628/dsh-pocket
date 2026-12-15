# dsh-pocket

把 DeepSeek Harness 装进 iPhone 的私人构建。仓库里只有**换皮补丁**和**构建流程**，不存上游源码。

上游：[ccch1mneyyy/dsh-Go](https://github.com/ccch1mneyyy/dsh-Go)（AGPL-3.0）

## 内容

| 文件 | 作用 |
|---|---|
| `rebrand.patch` | 3.4 MB（含二进制），把上游品牌换成 `DSH Pocket` / `com.dshpocket.app`：691 处文案 + 73 个图标资产 |
| `.github/workflows/ios-unsigned.yml` | GitHub macOS runner 上拉源码 → 打补丁 → `flutter build ios --release --no-codesign` → 出未签名 IPA |
| `scripts/brand.py` | 文案/包名换皮，补丁的生成工具 |
| `scripts/make_icons.py` | 生成图标：iOS 4 套 1024 AppIcon + 4 张 512 LaunchIcon；Android 5 密度 × 4 主题 × 3 形态 |
| `scripts/apply_icons.py` | 把图标资产装进上游工作树，并改写 Android 渐变背景与 themed-icon 矢量 |

## 图标

图形是「口袋里探出的鲸尾」，四个主题各一套（深海蓝 / 霜白 / 墨黑 / 夜紫），与上游的主题切换机制对齐：

```powershell
python scripts\make_icons.py                        # 生成 icons/
python scripts\apply_icons.py --src <上游工作树>
```


## 出包

Actions → **ios-unsigned** → Run workflow。约 40–70 分钟。

产物：该次 run 的 Artifacts → `dsh-pocket-unsigned.ipa`。

## 安装（Windows 可用）

1. 下 IPA
2. Sideloadly 拖入，填 Apple ID，Start
3. iPhone：设置 → 通用 → VPN与设备管理 → 信任
4. 打开

免费 Apple ID 的限制：7 天有效期、最多 3 个 App、**不能注册 App Group**。包里带 `ShareExtension` / `CompanionWidget` 时签名可能报 App Group 不匹配，这时解压 IPA 删掉 `Payload/Runner.app/PlugIns/*.appex` 再压回去重签。

## 上游更新

```bash
git clone https://github.com/ccch1mneyyy/dsh-Go.git /tmp/up
cd /tmp/up && git checkout <new-sha>
python /path/to/scripts/brand.py --root . \
  --name "DSH Pocket" --bundle com.dshpocket.app --scheme dshpocket \
  --repo 3446628/dsh-pocket
git diff > rebrand.patch      # 覆盖本仓库同名文件
```

同时把 `ios-unsigned.yml` 里的 `UPSTREAM_SHA` 改成新 commit。

## 换皮覆盖范围

- iOS：`Info.plist`（显示名 / URL scheme `dshpocket` / UTType / App Group）、`project.pbxproj` 的 `PRODUCT_BUNDLE_IDENTIFIER`、`.entitlements`
- Android：`applicationId`、`appLabel`、快捷指令 action 常量
- 文案：`app/lib/l10n` 下 208 个 arb，466 处「DSH Go」与仓库链接

代码文件**只在字符串字面量内替换**，Kotlin/Dart 的 `package`、`import` 一行未动。

**未改**（需要图片素材时自己替换）：`app/assets/brand/`、`AppIcon*.appiconset`、`mipmap-*`。上游署名与 LICENSE 保留，符合 AGPL。
