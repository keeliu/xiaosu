## 1. 规范与设计

- [x] 1.1 研读参考页面（普拉司网 PC HOPELEX PC-1100 物性表）与小塑现网物性表数据/接口
- [x] 1.2 编写 proposal.md、两份 spec delta 与 design.md

## 2. 后端物性表读模型

- [x] 2.1 在 `matching/properties.py` 补充物性分类、展示顺序只读字典（不改校验结构）
- [x] 2.2 在 `services/masterdata.py` 实现已发布有效产品目录与单产品分组物性表查询/序列化
- [x] 2.3 在 `routers/masterdata.py` 注册 `GET /api/v1/datasheets` 与 `GET /api/v1/datasheets/{product_id}`
- [x] 2.4 在 `tests/test_masterdata.py` 增加目录可见性、详情分组/多条件/空组/404 与字段裁剪测试
- [x] 2.5 同步 `docs/api/openapi.json`（与 `docs/technical-spec.md` 如有接口清单）

## 3. 前端物性表阅读视图

- [x] 3.1 在 `client/src/api.js` 增加 datasheet 目录/详情方法与产品图片 URL 复用
- [x] 3.2 新增 `client/src/pages/PropertyDatasheet.jsx`：目录搜索、深链/默认选中、产品信息区、分类物性表、中文条件、缺失“未注明”、值类型标签、加载/空/错误/404 态
- [x] 3.3 在 `MasterDataPage.jsx` 的物性表 tab 增加“物性表 / 物性记录”视图切换与默认 datasheet、URL 同步、刷新 token，保留原记录管理功能
- [x] 3.4 在 `styles.css` 增加 `xs-datasheet*` 样式与 ≤900px 单列/表格横向滚动
- [x] 3.5 运行 `npm run build:client` 重建 `client/client.js`

## 4. 验证

- [x] 4.1 运行 `services/domain` pytest 物性相关用例并修复失败
- [x] 4.2 使用 ui-harness + 本地 Edge headless 验证：默认物性表、PA66 物性表、同属性多条件模拟数据（接口拦截注入 1.8MPa/0.45MPa 两行）、目录搜索、深链 product、窄屏 390px、加载/错误/空态、切回物性记录与筛选
- [x] 4.3 核对典型值免责声明、演示数据声明、中文条件与数值精度展示
- [x] 4.4 更新本 tasks.md 勾选并执行 `git diff` 自查（`git -c core.whitespace=cr-at-eol diff --check` 通过）
