# 重启终端后继续执行流程

## 截止 2026-04-22 的当前状态

- 项目目录：`/Users/aitlo/Py_Project/icnet_qq_collector`
- 虚拟环境、依赖和可编辑安装都已完成
- `paddlepaddle` 已补装，PaddleOCR 模型已缓存到本机
- 兼容性修复已完成：
  - `src/icnet_qq_collector/ocr.py`
  - `src/icnet_qq_collector/vision.py`
  - `src/icnet_qq_collector/desktop.py`
  - `src/icnet_qq_collector/visual_pipeline.py`
  - `requirements.txt`
- 当前不再新开 Chrome 窗口，只接管用户当前已登录的前台 Chrome 窗口/当前标签页
- 旧的直达结果页模板 `https://ic.net.cn/search/{part_no}.html` 已确认失效，打开会返回 `404`
- `visual` 链路已进一步改成：
  - 先读取前台 Chrome 窗口 bounds
  - 只对首页搜索区做局部 OCR
  - 只对结果表区域做局部 OCR
  - 区域截图默认走 `pyautogui`，避免坐标系和鼠标点击不一致
  - 搜索按钮 OCR 失败时，增加几何点击兜底
  - 结果区 OCR 现已启用预处理，并将坐标缩回原图坐标
  - 结果页弹出的升级弹窗会优先尝试点击 `暂不开通`
  - QQ hover 现会对同一行尝试多个候选点，而不是只试一个坐标

## 今天已确认的问题

1. 真实登录态首页可以正常打开，截图见：
   - `data/screenshots/real_home_probe.png`
   - `data/screenshots/home_ICM-42688-P_20260421_232916.png`
2. 首页搜索框可以通过 OCR 定位。
3. 之前一版会把型号填进首页搜索框，但没有真正提交查询。
4. 新版本已不再对整屏做 OCR，内存和等待时间明显低于昨天的版本。
5. 首页搜索提交和结果页裁剪已经打通，真实调试能稳定导出非空记录。
6. 已验证 `--max-rows 1` 可导出 1 条记录，`--max-rows 3` 可导出 3 条记录。
7. 当前主要剩余阻塞点是 QQ hover：
   - 已尝试供应商列周边多个 hover 点
   - 已放大 tooltip 截图范围
   - 但前 3 行仍全部 `manual_review`
8. 当前无残留 `visual` 采集进程。

## 明天继续时的操作

### 1. 进入项目并激活环境

```bash
cd /Users/aitlo/Py_Project/icnet_qq_collector
source .venv/bin/activate
```

### 2. 确认没有残留采集进程

```bash
ps -Ao pid,etime,stat,command | rg 'icnet_qq_collector\.cli inspect'
```

正常情况应无输出。

### 3. 手工准备浏览器

- 打开你当前已登录账号的 `Google Chrome`
- 保持目标窗口在前台
- 保持当前标签页可被脚本接管
- 不打开开发者工具

### 4. 先跑最小化验证

```bash
python -m icnet_qq_collector.cli inspect \
  --mode visual \
  --part-no ICM-42688-P \
  --max-pages 1 \
  --max-rows 1 \
  --log-level INFO
```

### 5. 明天优先验证的点

- 字段列映射是否还能继续收敛，减少 `part_no/manufacturer/lot_no` 错列
- 目标页面当前供应商行是否真的存在可 hover 的 QQ 入口
- 如存在 QQ 入口，真正的图标列到底在 `供应商` 左侧、右侧还是需要别的交互
- `data/output/*.csv` 是否能首次出现真实 `qq_number`

## 输出与参考

- 导出目录：`data/output/`
- 截图目录：`data/screenshots/`
- 只做语法检查时可运行：`python3 -m compileall src`
- 最近一次三行验证输出：`data/output/ICM-42688-P_20260422_203800.csv`
