# Ctrl Alt Ego 简体中文汉化

此仓库维护子非鱼汉化的可编辑译文、资源映射和构建脚本。玩家可从 [Releases](https://github.com/zfyu222/ctrl-alt-ego-hanhua/releases/) 下载补丁及安装说明。适用版本为 Steam Windows v1.5.9（Build 26543854）。[Steam 商店](https://store.steampowered.com/app/1571940/)

## 工程内容

- [正文译文](ctrl-alt-ego_text_translated.csv)与[资源映射](ctrl-alt-ego_text.mapping.json)逐条对应，覆盖界面、教程、字幕和剧情终端。
- [贴图译文](ctrl-alt-ego_images_text_translated.csv)和[坐标映射](ctrl-alt-ego_images_text.mapping.json)用于复核及调整游戏内标牌。已安装资源的容器和 Path ID 见[贴图资源清单](ImageText/texture_assets.json)。
- [语言包构建](build_locale.py)、[字体构建](build_locale_font.py)、[贴图回填](build_textures.py)与[资源差分](release_asset_delta.ps1)均可阅读和修改。

- [字幕声音提示](caption_sound_cues.json)维护「声音失真」「听不清」等画面可见文字。构建时同步应用到字幕文件及语言表，保留原有格式标记。

## 重建语言包

需要原版游戏、Python 3.12 和 PowerShell 7。先克隆 [StaticHanHua](https://github.com/zfyu222/StaticHanHua)，再把本仓库克隆到其 `Projects/ctrl-alt-ego` 下。从本仓库根目录执行下列命令，先把第一行改为本机 Steam 游戏根目录。

```powershell
$stock = 'D:/SteamLibrary/steamapps/common/Ctrl Alt Ego'
pwsh -File convert_locale.ps1 decode (Join-Path $stock 'Ctrl Alt Ego_Data/Localization$/en-gb') work/plain-en
python extract_locale.py work/plain-en work/ctrl-alt-ego_text.csv
$env:PYTHONPATH = (Resolve-Path '../../Tools/localization').Path
python build_locale.py . work/plain-en ctrl-alt-ego_text_translated.csv work/plain-zh-CN --source work/ctrl-alt-ego_text.csv
pwsh -File convert_locale.ps1 encode work/plain-zh-CN work/encoded-zh-CN
```

原文应从自己安装的对应游戏版本提取。用转换脚本再解码输出，可对照字幕时间码、语言表键和终端字段。下载包内的 `PATCH_MANIFEST.json` 提供最终部署哈希。

## 贴图、字体和补丁

资源适配器使用 UnityPy、Pillow 和 fonttools。可用 [贴图候选导出](export_texture_candidates.py) 从原版重取素材，再按贴图映射完成绘字和视觉检查。`build_textures.py` 需要经视觉验收的图片补丁清单和与之配套的原图清单。公开工程提供映射和适配器，完整贴图重建仍需自行生成这两份清单及中间贴图。

`build_locale_font.py` 将中文补入既有字体，需准备独立获得的 Noto Sans SC 可变字体。构建字体时使用贴图回填后的容器作为输入。`release_asset_delta.ps1` 用原版容器和回填容器制作差分。可用同一脚本应用差分并核对 SHA-256，玩家安装包会自动执行此步骤。发布封面来源见[素材记录](Dispatch/Artwork/source.json)。

## 发布记录

- [v1.1](https://github.com/zfyu222/ctrl-alt-ego-hanhua/releases/tag/v1.1) 修复 22 处字幕声音提示，补齐相关字形。
- [v1.0](https://github.com/zfyu222/ctrl-alt-ego-hanhua/releases/tag/v1.0) 首次发布。
