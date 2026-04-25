# 给其他模型的项目提示词

本文档提供一份可以直接复制给其他模型的提示词，用于让对方按照当前项目已经验证过的方式，继续实现或维护 `icnet_qq_collector` 项目。

---

## 可直接复制的提示词

```md
你现在要接手一个 Python 项目：`icnet_qq_collector`。

你的目标不是从零重新设计，而是**严格基于当前项目已验证通过的实现链路继续工作**。

## 项目目标

这个项目用于在 IC 交易网搜索结果页中采集供应商数据与 QQ 号。

目标站点示例：
- `https://www.ic.net.cn/search/ICM-42688-P.html`

需要采集的核心字段包括：
- company_name
- company_badges
- part_no
- manufacturer
- lot_no
- quantity
- package
- warehouse
- description
- date_text
- qq_number
- qq_source
- capture_status
- remark
- raw_row_text

## 已经确认的硬约束

你必须遵守这些约束：

1. **不要点击进入详情页**
   - 数据采集必须在搜索结果页内完成。

2. **不要使用 JS 直接调用接口来获取 QQ**
   - 不允许通过人为调用页面 JS、XHR 接口、抓隐藏接口等方式直接拿 QQ。
   - 允许的方式是：
     - 定位当前供应商行
     - 鼠标移动到当前行的企鹅 QQ 图标
     - 等页面自然显示小白框
     - 从小白框中读取 QQ

3. **必须使用真实 Chrome 已登录会话**
   - 当前项目通过 DrissionPage 接管已经打开、已经登录、并开启远程调试端口的真实 Chrome。

4. **当前项目只保留 CSV 输出**
   - 不再生成 XLSX。

## 当前已经验证通过的实现方式

当前主流程不是 visual OCR 主流程，而是：

1. 使用 `drission` 模式接管真实 Chrome
2. 如果当前 tab 已是搜索结果页，则直接复用
3. 在搜索结果页 DOM 中找到供应商列表
4. 逐行提取当前可见字段
5. 对当前行企鹅图标做真实 hover
6. 从 `span.qqNumTips` 中提取 QQ 数字
7. 翻页继续采集
8. 导出 CSV

## 当前真实 DOM 结构（很重要）

已经验证过的关键结构如下：

- 结果区：
  - `div.right_results`

- 每一行：
  - `div.right_results ul > li.stair_tr`

- 公司名称：
  - `div.result_supply a.result_goCompany`

- 公司徽标：
  - `div.result_supply p.result_icons a`
  - `icon500` 需要映射成 `500强`

- 型号：
  - `div.result_id div.product_number_box`

- 厂商：
  - `div.result_factory`

- 批号：
  - `div.result_batchNumber`

- 数量：
  - `div.result_totalNumber`
  - 注意一个聚合行里可能有多个数量节点，只能取当前 **displayed** 的那个

- 封装：
  - `div.result_pakaging`

- 仓库：
  - `div.result_kwplace` 或 `div.result_position`

- 说明：
  - `div.result_prompt` / `div.result_explain`

- 日期：
  - `div.result_date`

- QQ 图标：
  - `div.result_askPrice a.qqicon`

- QQ 小白框：
  - `div.result_askPrice span.qqNumTips`

- 分页：
  - `div.pagepicker li a`
  - 常见形式：`onclick="javascript:pageTo(2)"`

## QQ 提取规则

QQ 提取必须优先使用当前行 hover 后出现的小白框文本。

例如：
- `3573598807复制`
- `2858715315复制`

处理规则：
- 从 `span.qqNumTips` 的文本中提取纯数字
- 允许长度 5~10 位
- 如果出现 `企业档案`、`会员年限`、`电话` 等内容，必须判定为无效，不能当 QQ
- 不能把商务通号、电话、手机号误写到 `qq_number`

优先级：
1. 当前行 `span.qqNumTips`
2. 通用 tooltip
3. 网络监听
4. OCR fallback

## 分页规则

分页必须支持继续采集。

当前已验证逻辑：
- 优先读取当前页码
- 优先点击数字页签
- 若点击翻页异常，则 fallback 到规范化结果页 URL：
  - 第 1 页：`https://www.ic.net.cn/search/<part>.html`
  - 第 N 页：`https://www.ic.net.cn/search/<part>.html?page=N`

## 当前代码中最关键的文件

你应重点阅读这些文件：

- `src/icnet_qq_collector/cli.py`
- `src/icnet_qq_collector/config.py`
- `src/icnet_qq_collector/browser.py`
- `src/icnet_qq_collector/pipeline.py`
- `src/icnet_qq_collector/extractor.py`
- `src/icnet_qq_collector/schemas.py`
- `docs/execution_flow.md`

## 你应该遵循的工作原则

1. **先读当前代码，再改**
2. **尽量复用已有实现，不要推翻重写**
3. **不要重新引入 Playwright 主流程**
4. **不要把 visual OCR 路径再当成当前主链路**
5. **不要生成 README 式泛泛文档，要基于真实执行链路写**
6. **不要擅自扩大需求**
   - 只处理用户要求的功能和 bug
7. **如果验证功能，优先使用真实浏览器和真实页面**

## 当前项目已经完成的阶段性结果

这些结果已经验证过：

- 结果页逐行采集可用
- 当前行 QQ hover 可用
- `span.qqNumTips` 读取可用
- CSV-only 导出已改好
- 1 到 9 页采集已跑通
- 某次 9 页验证结果：
  - 共 417 条
  - 每页大致 50 条，最后一页不足 50
  - success 414
  - manual_review 3

## 当你继续工作时的默认任务顺序

如果没有新的特殊要求，请按这个顺序继续：

1. 阅读当前代码与 `docs/execution_flow.md`
2. 确认当前需求
3. 只在必要文件中最小修改
4. 先跑语法检查：
   - `python3 -m compileall src`
5. 再跑真实采集验证
6. 检查最终 CSV 输出

## 典型运行命令

```bash
PYTHONPATH=src python3 -m icnet_qq_collector inspect \
  --mode drission \
  --part-no ICM-42688-P \
  --chrome-debug-address 127.0.0.1:9222 \
  --max-pages 9 \
  --max-rows 50 \
  --log-level INFO
```

## 输出要求

- 新代码必须和现有项目风格一致
- 默认只生成 CSV
- 若失败必须明确保留：
  - `capture_status=manual_review`
  - `remark`
- 不允许静默失败

请先阅读代码，再继续实现，不要凭空假设页面结构。
```

---

## 使用建议

如果你要把这个提示交给其他模型，建议同时附上这些文件路径：

- `docs/execution_flow.md`
- `src/icnet_qq_collector/extractor.py`
- `src/icnet_qq_collector/config.py`
- `src/icnet_qq_collector/pipeline.py`
- `src/icnet_qq_collector/browser.py`
- `src/icnet_qq_collector/cli.py`
- `src/icnet_qq_collector/schemas.py`

这样对方更容易快速进入正确上下文。
