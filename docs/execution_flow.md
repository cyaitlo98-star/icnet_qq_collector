# ICNET QQ Collector 执行流程

本文档描述当前项目代码的**实际执行链路**，以已经验证通过的 `drission` 搜索结果页采集模式为准。

## 1. 入口

命令入口在：

- `src/icnet_qq_collector/cli.py`

当前 CLI 主要参数：

- `inspect`
- `--mode {visual,drission}`
- `--part-no <型号>`
- `--max-pages <页数上限，可选>`
- `--max-rows <每页最多采集行数>`
- `--chrome-debug-address 127.0.0.1:9222`
- `--log-level`

执行顺序：

1. CLI 解析参数
2. 通过 `load_runtime_config()` 构造运行配置
3. 根据 `--mode` 选择采集管线
4. 当前推荐模式是 `drission`

## 2. 运行配置

配置定义在：

- `src/icnet_qq_collector/config.py`

关键配置包括：

- Chrome 调试地址
- 截图目录 `data/screenshots/`
- 输出目录 `data/output/`
- `max_pages`（可选上限；当为 0 时自动采到最后一页）
- `max_rows`
- hover 等待时间
- 搜索结果页选择器候选项

## 3. 浏览器接管

浏览器接管逻辑在：

- `src/icnet_qq_collector/browser.py`

当前行为：

1. 只支持接管**已经打开并已登录**的真实 Chrome
2. 需要 Chrome 以远程调试端口启动，例如：`127.0.0.1:9222`
3. 不主动新建一个全新浏览器会话

对应对象：

- `BrowserManager`
- `BrowserBundle`

## 4. 管线入口

Drission 模式执行入口在：

- `src/icnet_qq_collector/pipeline.py`

流程：

1. `CollectorPipeline.run()` 调用 `BrowserManager.open()`
2. 创建 `IcNetExtractor`
3. 调用 `extractor.collect(part_no, max_pages)`
4. 采集结束后调用导出逻辑

## 5. 搜索结果页定位

结果页主逻辑在：

- `src/icnet_qq_collector/extractor.py`

### 5.1 打开或复用搜索结果页

`IcNetExtractor.open_search_page()` 的行为：

1. 如果当前 tab 已经是 `https://www.ic.net.cn/search/<part>.html` 结果页，则直接复用
2. 如果当前结果页不是第 1 页，则先归一化回第 1 页 URL
3. 如果当前不是结果页，则进入 IC 首页并执行搜索
4. 如页面跳到登录页，则抛出异常并停止

### 5.2 当前使用的结果页 URL 模型

- 第 1 页：`https://www.ic.net.cn/search/<part>.html`
- 第 N 页：`https://www.ic.net.cn/search/<part>.html?page=N`

## 6. 结果页 DOM 结构

当前已经验证过的搜索结果页关键结构：

- 整个结果区域：`div.right_results`
- 行容器：`div.right_results ul > li.stair_tr`
- 公司名称：`div.result_supply a.result_goCompany`
- 公司徽标：`div.result_supply p.result_icons a`
- 型号列：`div.result_id div.product_number_box`
- 厂商列：`div.result_factory`
- 批号列：`div.result_batchNumber`
- 数量列：`div.result_totalNumber`
- 封装列：`div.result_pakaging`
- 仓库列：`div.result_kwplace` / `div.result_position`
- 说明列：`div.result_prompt` / `div.result_explain`
- 日期列：`div.result_date`
- 询价区：`div.result_askPrice`
- QQ 图标：`div.result_askPrice a.qqicon`
- QQ 小白框：`div.result_askPrice span.qqNumTips`
- 分页条：`div.pagepicker li a`

## 7. 每页供应商采集流程

每页采集逻辑：

1. 通过 `_get_data_rows()` 找到所有可见 `li.stair_tr`
2. 过滤掉非供应商结果行
3. 对每条行调用 `_extract_base_row()`
4. 提取并写入：
   - `company_name`
   - `company_badges`
   - `part_no`
   - `manufacturer`
   - `lot_no`
   - `quantity`
   - `package`
   - `warehouse`
   - `description`
   - `date_text`
   - `raw_row_text`
5. 再对当前行执行 QQ hover 捕获

注意：

- 当前逻辑只取**当前可见节点**
- 不使用隐藏的聚合节点内容
- 不进入详情页

## 8. QQ 捕获流程

QQ 捕获逻辑在 `_probe_row_qq()`。

执行顺序：

1. 在当前行内通过 `_find_qq_icon()` 定位可见企鹅图标
2. 调用 `human_hover()` 做拟人化鼠标悬停
3. 等待 `hover_wait_seconds`
4. 优先读取当前行的 `span.qqNumTips`
5. 从类似 `3573598807复制` 这种文本中提取纯数字 QQ
6. 如果当前行 tip 没有成功，再尝试通用 tooltip 文本
7. 再尝试网络监听结果
8. 最后才回退到截图 OCR

当前优先级：

1. 行内 DOM tip：`span.qqNumTips`
2. 通用 tooltip
3. 网络返回
4. OCR fallback

错误保护：

- 如果文本里出现 `企业档案 / 会员年限 / 电话` 等资料卡标记，则拒绝把它当 QQ
- 避免把电话、商务通号误写入 `qq_number`

## 9. 分页流程

分页逻辑在：

- `goto_next_page()`
- `_current_page_number()`
- `_find_numeric_page_link()`
- `_build_results_page_url()`
- `_detect_total_pages()`

当前流程：

1. 先在 `div.pagepicker` 中识别当前页码和可见数字页签
2. 如果未显式设置 `--max-pages`，则自动探测总页数
3. 优先点击数字页签翻页
4. 如果点击翻页失败，则回退到规范化结果页 URL
5. 进入下一页后继续按同样流程逐行采集
6. 默认自动采到最后一页

## 10. 导出结构

导出字段来自：

- `src/icnet_qq_collector/schemas.py`

核心字段：

- `query_part_no`
- `page_no`
- `row_no`
- `company_name`
- `company_badges`
- `part_no`
- `manufacturer`
- `lot_no`
- `quantity`
- `package`
- `warehouse`
- `description`
- `date_text`
- `qq_number`
- `qq_source`
- `capture_status`
- `capture_time`
- `remark`
- `raw_row_text`

其中：

- `qq_source` 当前常见为 `dom`
- `capture_status` 当前常见为 `success` 或 `manual_review`

## 11. 当前推荐执行方式

推荐命令：

```bash
PYTHONPATH=src python3 -m icnet_qq_collector inspect \
  --mode drission \
  --part-no ICM-42688-P \
  --chrome-debug-address 127.0.0.1:9222 \
  --max-rows 50 \
  --log-level INFO
```

如果只想做调试上限控制，也可以额外传：

```bash
--max-pages 3
```

使用前提：

1. 真实 Chrome 已启动并开启远程调试端口
2. 该 Chrome 已手工登录 ICNET
3. 当前页面可进入搜索结果页

## 12. 当前实现结论

当前项目已经验证通过的链路是：

- 停留在搜索结果页
- 自动判断总页数并分页采集
- 逐行读取当前可见供应商字段
- hover 当前行企鹅图标
- 从 `span.qqNumTips` 提取 QQ
- 只导出 CSV

当前文档以这条已验证链路为准，而不是旧的 visual/OCR 主流程。
