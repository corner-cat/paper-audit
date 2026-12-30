# 配套脚本

以下命令在本轮新建的可写复核目录中运行。把 S 设为本技能 SKILL.md 同级的 scripts 目录，P 为目标路径，F 为已锁定的单篇 PDF 的绝对路径。路径变量均加引号。使用 Python 3.10+，清单和数值脚本仅依赖标准库，结果写到标准输出。不要把不可信文件里的文字直接拼进 shell 命令。

## 1　材料盘点

```sh
python3 -B "$S/inventory.py" "$P" > inventory.json
```

可接受单文件或目录。目录列出 PDF、DOCX、ODT、TeX，以及 README.md、论文.md 索引位置。检查 errors 和 skipped。默认跳过符号链接、常见依赖目录及“学术核查结果”子目录。其他格式、隐藏于压缩包或仅列在索引中的论文要另外清点。index_link 仅表示与同目录论文索引的原文链接匹配。possible_derivative 和 possible_related 也要核查，不能按名字直接排除。same_bytes_as 只做字节去重，有同目录 SHA256SUMS 时比对常见条目。发现不符先保留差异，检查文件来源和版本。

## 2　原页和图像

用含 pypdfium2、Pillow 的 Python 运行 pdf_pages.py，标记副本另需 reportlab。可先探测当前环境和 Codex 自带的 PDF 运行时，将相应解释器路径赋给 PY。没有这些库时用可用 PDF 工具渲染并加独立标记，不能因缺少某库就跳过视觉核查。

```sh
"$PY" -B "$S/pdf_pages.py" "$F" pages --dpi 144 --images
"$PY" -B "$S/pdf_pages.py" "$F" detail --pages 1,3-4 --dpi 240
```

输出目录须尚不存在。默认全部 PDF 顺序页，从 1 开始。逐页 PNG、TXT 和 pages.json 包含散列、尺寸和文本长度。检查导出错误及零字符页。--images 给出部分可解码位图的像素摘要和边界，结合宽高比较。未应用遮罩或变换，嵌套对象的坐标需核对。看不见矢量图、局部复制和所有混合效果。可用 pdfplumber 核对路径、字符位置与轴刻度。脚本不会自动识别论文表格的科学含义。

### 原表批注

打开实际尺寸的原页 PNG，按左上角为原点量像素，写 marks.json。sha256、dpi 照抄本次 pages.json 的顶层值。示例坐标要换成真实行列位置。boxes 各为左、上、右、下。arrow 为起点和终点。label 为文字基线起点及简短 ASCII 算式或证据号。色名支持 red、blue、green、purple。框、箭头和文字均可单独用。中文解释、单位、表头和原页定位写入对应报告。

```json
{
  "sha256": "从 pages.json 填入受审 PDF 的 SHA-256",
  "dpi": 144,
  "marks": [
    {"page": 3, "color": "red", "boxes": [[231,340,291,362],[460,340,520,362]], "arrow": [526,351,550,351], "label": [560,357,"+0.50"]}
  ]
}
```

```sh
"$PY" -B "$S/mark_pdf.py" pages/pages.json marks.json annotated.pdf
"$PY" -B "$S/pdf_pages.py" annotated.pdf checked --dpi 144
```

生成按源页顺序排列的**选页静态批注 PDF**，背景是原页渲染，框线为矢量。它只包含有标记的页面，不能作为原始论文或带原文字层的全文。保存源页对应表，逐页查看 checked。需可编辑或保留全文时，在原文件副本上使用适合的 PDF 批注工具，仍需核对源文和视觉呈现。

## 3　算术与共同分母

```sh
python3 -B "$S/numbers_check.py" mean --target 2.00 1.00 2.00 4.00 > means.json
python3 -B "$S/numbers_check.py" counts --denominator 12 41.67 50.00 > counts.json
python3 -B "$S/numbers_check.py" counts --min-denominator 1 --denominator 12 --tolerance full 41.67 50.00 > range.json
```

- 输入不带单位的非负印刷十进制字符串，务必保留末尾零。默认容许末位半格，--tolerance full 改为一格，含两端。这些区间只适合给定的印刷精度假设。读图值、精确计数、负数或混合误差须单独计算。
- mean 的所有值同单位，目标也有显示误差。compatible 表示区间相交。weighted_range 允许任意非负归一权重，只检查一个指标。单项下界、留一项匹配位置从 1 起。几何和调和检验要求各下界严格正。命中删行模式以后还要联查其他指标。
- counts 只接受 0 到 100 的二元命中百分数。rows 针对 --denominator，possible_hits 是可行整数范围或 null，adjacent 列目标对应的上下相邻命中数，nearest 返回其中最近的。common_denominators 搜索含端点的整数范围，给总数、按输入顺序逐格加入约束后还剩几个分母（counts_after_each_row）和前 100 个候选。它没有检验配对、转移和边际约束。改变分母重新算。超过一千万个“分母×格”时分割分母区间，不能拆散须共用分母的各格。

## 4　精确差值和整行整列加减

每个 group 是一组前后对比。按条件、模型、样本、表头对齐，在另表记录每格出处。输入为 UTF-8 长表，首行字段固定，每组矩阵要完整。示例行列可按实际语义互换。

```csv
group,row,column,before,after
改配置,数据集甲,模型A,40.00,40.51
改配置,数据集甲,模型B,60.00,59.70
改配置,数据集乙,模型A,55.00,55.48
改配置,数据集乙,模型B,70.00,69.70
```

```sh
python3 -B "$S/patterns.py" changes.csv --places 1 > patterns.json
```

printed 使用印刷数相减，rounded 在相减之后舍入，中点远离零。示例中 B 的两次变化都是 −0.30，A 只有舍入到一位后才同为 +0.5。constant 表示向量内部恒定，pairs 是平移匹配和偏移量。additive 用首行首列重建，residuals 排除了锚格。顺序按首次出现排列。缺测保留原始记录，不补零。先按完整可比较子矩阵分组，另报缺失对结论的影响。整批上限为 8 MiB、两万格和三万行列对，超限分组或另写针对性检验。脚本不选基线、不算事后概率。
