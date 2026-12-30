## Why

当前的「基础资料 → 物性表」把 12 个产品的 65 条物性记录拉平成一张按物性代码排序的管理列表：首屏只看到不同产品的「密度」，测试条件直接拼接英文键名（如 `temperature_c=23`），没有按产品汇总的物性表，也没有物理/机械/热性能等分类。用户想了解一个牌号的完整物性时，需要在多页记录间来回翻找并自行归并，无法像参考的普拉司网物性表页面（PC HOPELEX PC-1100 韩国乐天化学）那样按产品通读。

参考页面以“单产品 + 物性表”为核心：产品名称与典型应用/特性/等级在前，表格按物性类别分组，列固定为「物性 / 测试条件 / 测试方法 / 测试结果 / 测试单位」，同一属性的不同测试条件各占一行且共用属性名。小塑已有发布的物性五元组数据、产品发布/有效期口径和系统配置中的“演示数据声明”，可以在不改变数据生产流程的前提下补上这层面向选材的只读物性表。

## What Changes

- 新增两个只读物性表接口：`GET /api/v1/datasheets` 返回已发布且有效产品的物性表目录；`GET /api/v1/datasheets/{product_id}` 返回单个产品的展示信息与按性能分类分组的物性表。
- 物性表读模型只使用 `published` 且在有效期内的产品与物性记录；草稿、待审、已退役、已过期内容不进入物性表，也不携带成本、毛利等非展示字段。
- 「基础资料 → 物性表」默认进入产品级“物性表”阅读视图：左侧产品目录可搜索并支持深链选中，右侧显示产品摘要、特性/应用标签、分类物性表（中文条件与值类型提示）和典型值免责声明。
- 保留原记录列表为同一 tab 下的“物性记录”视图（`view=records`），筛选、分页、详情抽屉、发起变更和导入数据入口不退化。
- 更新 OpenAPI 描述与后端测试；不新增数据库迁移、不新增依赖、不改变物性五元组的录入与审批规则，也不新增价格、替代型号或认证上传功能。

## Capabilities

### New Capabilities

（无。本次是在既有能力上补充产品级物性表读模型与阅读视图。）

### Modified Capabilities

- `structured-master-data`：新增“已发布产品物性表读模型”要求，规定可见性口径、分类分组、同属性多条件合并、数值与条件语义以及典型值/免责声明。
- `workbench-experience`：新增“物性表产品数据表视图”要求，规定默认视图、目录与深链、响应式、加载/空/错误态，以及管理记录视图的保留。

## Impact

- 后端：`services/domain/app/routers/masterdata.py`、`services/domain/app/services/masterdata.py`、`services/domain/app/matching/properties.py` 或同域只读模块、`services/domain/tests/test_masterdata.py`。
- 前端：`plugins/xiaosu-workbench/client/src/pages/MasterDataPage.jsx`、新增物性表展示组件、`plugins/xiaosu-workbench/client/src/api.js`、`plugins/xiaosu-workbench/client/src/styles.css`，构建产物 `plugins/xiaosu-workbench/client/client.js`。
- 文档：`docs/api/openapi.json`、`docs/technical-spec.md`（如有接口清单需要同步）。
- 不影响：数据库结构、G0/G1/G2 审批门禁、既有物性记录的写路径与权限、其他基础资料 tab。
