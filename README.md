# ICNET QQ Collector

用于在真实 Chrome 环境中，以拟人化方式采集 IC 交易网页面上的公司信息与 QQ 号。

当前推荐链路：

1. 使用 `drission` 模式接管一个**已登录**且已开启远程调试端口的真实 Chrome
2. 停留在 IC 搜索结果页 `https://www.ic.net.cn/search/<part-no>.html`
3. 在结果页中逐行定位供应商
4. 对当前行企鹅 QQ 图标执行真实鼠标 hover
5. 从 `span.qqNumTips` 读取 QQ 号
6. 只导出 `csv`
7. 默认自动判断总页数并继续采集到最后一页

详细流程见 [docs/execution_flow.md](docs/execution_flow.md)。

## 快速开始

```bash
cd /Users/aitlo/Py_Project/icnet_qq_collector
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-build-isolation
```

推荐执行方式：

```bash
PYTHONPATH=src python3 -m icnet_qq_collector inspect \
  --mode drission \
  --part-no ICM-42688-P \
  --chrome-debug-address 127.0.0.1:9222 \
  --max-rows 50
```

也可以直接使用安装后的脚本入口：

```bash
icnet-qq-collector inspect --mode drission --part-no ICM-42688-P --chrome-debug-address 127.0.0.1:9222
```

## 使用前提

- 手工打开真实 Chrome
- 该 Chrome 已登录 ICNET
- 以远程调试端口启动 Chrome，例如 `--remote-debugging-port=9222`
- 结果页可正常打开

## 说明

- 当前主流程以 `drission` 搜索结果页采集为准。
- 不进入详情页。
- 不直接用 JS 调 QQ 接口。
- 通过 hover 当前行企鹅图标，读取页面自然出现的小白框 QQ。
- 当前只生成 `data/output/*.csv`。
- 默认自动判断总页数并采集到最后一页。
- `--max-pages` 现在仅作为可选上限，用于调试或限流。
- hover 失败时会回落为 `manual_review`，避免误写电话/商务通号。

## 输出

导出文件默认位于：

- `data/output/*.csv`

失败截图默认位于：

- `data/screenshots/`
