# yimeng-ci-templates

全账号可复用的 GitHub Actions 工作流底座（plan2《全仓体检与突破拓展方案》P0 首位）。

四个模板都**不是凭空设计**，每一处差异点都对应本账号已发生过的真实故障：

| 模板 | 解决的真实故障 | 判据 |
|---|---|---|
| `python-gate.yml` | 测试目录存在但仓未声明依赖 → pytest 失败只打 warning，看起来在跑其实不设防（garden-adapter-core 实况） | 声明依赖 = 门禁；未声明 = `::warning::` 提示 + 明说 |
| `docker-publish.yml` | YAML 里写 Python `.format()` 占位符 `{0}` → 一批仓的 docker-publish 静默失败（plan2 病灶 2） | 校验器对 run 块里的 `{0}/{1}` 直接判红；发布后 `imagetools inspect` 读回 manifest，不许只看 push 退出码 |
| `pypi-release.yml` | Windows 打出的 sdist 带 PAX 全局头/非确定 mtime → 上传被拒（drive-gate-rav4 v0.3.1 release 失败）；2026-12-25 PyPI 登录告警 → 长期 token 是暴露面 | 固定 ubuntu + `SOURCE_DATE_EPOCH`；产物含 `pax_global_header` 判红；只用 OIDC Trusted Publishing，仓库零凭据 |
| `windows-determinism.yml` | conformance-kit 在 windows-latest 3.12 产物哈希不稳定（12-28 记录） | 同一 runner 连续构建两次，sha256 逐位对比；`core.autocrlf false` 先行 |

## 用法

各仓 `.github/workflows/ci.yml` 里改为调用本仓：

```yaml
jobs:
  gate:
    uses: YIMENGLAOSHI/yimeng-ci-templates/.github/workflows/python-gate.yml@main
    with:
      python-versions: '["3.11", "3.12"]'
      test-dir: "tests"
```

发布镜像（tag 触发）：

```yaml
jobs:
  docker:
    if: startsWith(github.ref, 'refs/tags/')
    uses: YIMENGLAOSHI/yimeng-ci-templates/.github/workflows/docker-publish.yml@main
    with:
      image-name: my-repo-name
```

发布 PyPI：在 release 上触发，仓库**不需要**任何 PyPI secret（Trusted Publishing 需在
PyPI 项目侧将本仓与工作流文件登记为 trusted publisher，一次性配置）。

Windows 确定性检查：

```yaml
jobs:
  determinism:
    uses: YIMENGLAOSHI/yimeng-ci-templates/.github/workflows/windows-determinism.yml@main
```

### 调用方权限必须覆盖被调用方（实测坑）

被调用的可复用工作流**不能取得比调用方更多的权限**，否则 run 以 `startup_failure`
结束、不产生任何 job，且 API 不返回注释。调用 `docker-publish.yml`（需
`packages: write`）时，调用方必须自己声明：

```yaml
permissions:
  contents: read
  packages: write
```

`pypi-release.yml` 同理，需要 `id-token: write`。

## 模板自检

`tools/validate_templates.py` 零依赖，六条判据（format 占位符 / 未声明 input 引用 /
缺 workflow_call / 缺 permissions / job 无 steps / 长期密钥名）全部来自上面表格里的真实故障。
本仓 CI 每次推送都会跑它。

## 迁移原则

存量仓**不一次性切换**（plan2 明确要求避免大批量互相依赖的未稳重构）：
先挑 1 个仓试点 `python-gate`，跑绿后在窗口期逐仓迁移，每迁移一个仓观察一周内 CI 结论。
