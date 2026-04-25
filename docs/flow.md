# IC 交易网公司与 QQ 号采集流程

## 当前主流程

当前项目的主采集流程已经切换为：

1. `drission` 模式接管一个已登录、已开启远程调试端口的真实 Chrome
2. 进入或复用搜索结果页 `https://www.ic.net.cn/search/<part-no>.html`
3. 在结果页 `div.right_results ul > li.stair_tr` 中逐行定位供应商
4. 提取当前可见字段：公司、徽标、型号、厂商、批号、数量、封装、仓库、说明、日期
5. hover 当前行 `div.result_askPrice a.qqicon`
6. 从 `span.qqNumTips` 读取 QQ
7. 默认自动判断总页数并翻页采集到最后一页
8. 只导出 `csv`

详细执行链路见 [execution_flow.md](execution_flow.md)。

## 关键原则

- 不进入详情页
- 不直接用 JS 调 QQ 接口
- 只读取页面自然显示的 hover 结果
- QQ 优先从 `span.qqNumTips` 提取
- 若失败，则回落为 `manual_review`

## 关键 DOM 结构

- 结果区：`div.right_results`
- 行：`div.right_results ul > li.stair_tr`
- 公司：`div.result_supply a.result_goCompany`
- 徽标：`div.result_supply p.result_icons a`
- QQ 图标：`div.result_askPrice a.qqicon`
- QQ tip：`div.result_askPrice span.qqNumTips`
- 分页：`div.pagepicker li a`

## 输出

当前只保留：

- `data/output/*.csv`

调试截图仍保留在：

- `data/screenshots/`
    extractor.py
    ocr.py
    pipeline.py
    cli.py
  data/
    screenshots/
    output/
  requirements.txt
  README.md
```

## 11. 测试路线

第一阶段只验证关键链路，不追求全量采集：

1. 手工打开真实 Chrome 并最大化窗口
2. 进入指定页面
3. 执行一次全屏截图 OCR
4. 成功分组出第一页公司行
5. 对第一条公司记录推断 hover 点并执行悬停
6. 对浮层区域截图并识别 QQ
7. 输出一条成功样例

第二阶段再补：

- 多行循环
- 多页采集
- 失败重试
- Excel 导出

## 12. 当前实现原则

本项目优先实现以下顺序：

1. 流程文档
2. 项目骨架
3. 视觉自动化驱动
4. 全屏 OCR 行分组
5. hover 获取 QQ
6. 辅助模式补充
7. 导出结果

这样可以确保先打通最关键的页面交互链路，再继续补足可靠性与批量能力。
