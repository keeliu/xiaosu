# CI 工作流模板

本目录的 `github-actions-ci.yml` 是 GitHub Actions 配置模板，包含三个 job：

1. **openspec**：`npx @fission-ai/openspec@2.4.2 validate --all --strict --no-interactive`
2. **domain-service**：安装 `services/domain/requirements.txt`、运行 `pytest -q`、执行 Alembic 迁移冒烟
3. **client-bundle**：安装 npm 依赖、校验设计令牌、构建并检查 Client 产物、检查生成文件无漂移

## 为什么没有直接放在 `.github/workflows/ci.yml`

本次交付推送时，环境中已保存的 GitHub 凭据是仅含 **`repo`** 权限的 Personal Access Token（缺少 **`workflow`** 权限）。GitHub 拒绝任何创建/更新 `.github/workflows/*` 的推送：

```text
refusing to allow a Personal Access Token to create or update workflow `.github/workflows/ci.yml` without `workflow` scope
```

因此本次先把工作流作为模板提交（仓库内容不丢失），**未在 GitHub Actions 上真实运行过**。本地已按相同步骤执行并通过（见 `docs/acceptance.md` §2、`scripts/check-all.ps1`）。

## 启用步骤

- 方式 A（推荐）：给已保存的 GitHub 凭据补充 `workflow` 权限（经典 PAT 勾选 `workflow`；或重新 `git credential-manager` 登录），然后执行：

  ```powershell
  New-Item -ItemType Directory -Force -Path .github\workflows | Out-Null
  Copy-Item ci\github-actions-ci.yml .github\workflows\ci.yml
  git add .github/workflows/ci.yml
  git commit -m "ci: 启用 GitHub Actions 工作流"
  git push
  ```

- 方式 B：通过 SSH（部署密钥）推送时不受 PAT `workflow` 权限限制，同样按上面命令复制、提交并推送即可。

启用后请在仓库 **Actions** 页核对最近一次 `CI` 运行结果，并把状态补录到 `docs/acceptance.md` §3.4 T06/§5。
