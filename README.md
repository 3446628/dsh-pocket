# dsh-pocket

把 DeepSeek Harness 装进 iPhone 的私人构建。仓库里只有**换皮补丁**和**构建流程**，不存上游源码。

上游：[ccch1mneyyy/dsh-Go](https://github.com/ccch1mneyyy/dsh-Go)（AGPL-3.0）

## 内容

| 文件 | 作用 |
|---|---|
| `rebrand.patch` | 659 KB，把上游品牌换成 `DSH Pocket` / `com.dshpocket.app`（691 处，161 文件） |
| `.github/workflows/ios-unsigned.yml` | GitHub macOS runner 上拉源码 → 打补丁 → `flutter build ios --release --no-codesign` → 出未签名 IPA |
| `scripts/brand.py` | 补丁的生成工具，上游升级后重新跑它 |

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
