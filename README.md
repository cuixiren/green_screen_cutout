# Green Screen Cutout Tool

一个通用的绿幕抠图工具。只需要提供一张带绿幕背景的图片路径，脚本就会自动去除绿色背景、裁掉多余透明边，并导出透明 PNG 成品图。

## 环境要求

- Python 3.10+
- `Pillow`
- `numpy`

安装依赖：

```bash
pip install pillow numpy
```

## 最简单用法

```bash
python green_screen_cutout.py path/to/source.png
```

运行后会在原图同目录下导出：

```text
source_cutout.png
```

## 常用用法

指定输出文件：

```bash
python green_screen_cutout.py path/to/source.png --output path/to/result.png
```

导出到固定尺寸透明画布，例如 256x256：

```bash
python green_screen_cutout.py path/to/source.png --target-size 256
```

如果绿幕特别纯、特别亮，可以尝试更严格的绿色判断：

```bash
python green_screen_cutout.py path/to/source.png --green-mode strict
```

## 参数说明

- `input`：带绿幕的输入图片路径
- `--output` / `-o`：输出 PNG 路径
- `--green-mode`：绿色识别模式，`soft` 适合一般情况，`strict` 适合纯亮绿幕
- `--target-size`：把成品放到 `N x N` 的透明画布上
- `--padding`：目标画布内的透明边距
- `--crop-padding`：抠图后保留在主体外侧的额外像素
- `--alpha-threshold`：裁切前景时采用的 alpha 阈值
- `--no-despill`：关闭边缘去绿处理

## 处理特点

- 只删除与图片边缘连通的绿色区域，尽量避免误删前景内部的绿色细节
- 会对靠近透明边缘的绿色溢色做额外清理，减少绿边
- 默认自动裁切主体，让导出的成品图更干净

## 文件说明

- `green_screen_cutout.py`：主脚本
- `.gitignore`：忽略缓存和输出文件
