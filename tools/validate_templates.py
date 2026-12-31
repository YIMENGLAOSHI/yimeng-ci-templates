"""模板自检：yimeng-ci-templates 的可复用工作流必须满足的硬性判据。

零依赖（stdlib 的 yaml 解析用不上，所以做结构级检查：本文件按缩进与
关键行判定，避免引入 PyYAML 依赖）。判据全部来自本账号已发生过的真实故障：

  1. run 块里出现 Python .format() 占位符 {0}/{1} —— docker-publish 曾因
     这个错全批静默失败（plan2 病灶 2）。
  2. workflow_call 入参被引用但未声明（pypi-release 曾用过 inputs.publish-now
     而没声明）。
  3. 可复用工作流缺 workflow_call 触发器。
  4. 缺 permissions 块（最小权限约定）。
  5. job 无 steps。
  6. 直接使用长期密钥名（PYPI_API_TOKEN 等）—— 账号 2026-12-25 有 PyPI 登录告警。

用法：python tools/validate_templates.py   （退出码 0 = 全过）
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(HERE, ".github", "workflows")

FMT_PLACEHOLDER = re.compile(r"\{[0-9]\}")              # Python format 占位符
INPUT_REF = re.compile(r"inputs\.([a-z0-9_-]+)")
PYPI_TOKEN = re.compile(r"PYPI_API_TOKEN|TWINE_PASSWORD|pypa_token", re.I)

fail = []


def lines_of(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read().split("\n")


def workflow_names(path):
    ls = lines_of(path)
    declared, used = set(), set()
    in_inputs = False
    for l in ls:
        if re.match(r"\s{6,}[a-z0-9_-]+:", l) and "description:" not in l:
            if in_inputs and l.startswith("      "):
                declared.add(l.strip().split(":")[0])
        if "inputs:" in l and not l.strip().startswith("#"):
            in_inputs = True
            continue
        if in_inputs and re.match(r"^\S", l):
            in_inputs = False
        m = INPUT_REF.search(l)
        if m:
            used.add(m.group(1))
    return declared, used


for fn in sorted(os.listdir(WF)):
    if not fn.endswith((".yml", ".yaml")):
        continue
    p = os.path.join(WF, fn)
    t = open(p, encoding="utf-8").read()
    ls = lines_of(p)
    declared, used = workflow_names(p)

    reusable = re.search(r"^  workflow_call:", t, re.M) is not None
    if reusable and "workflow_call" not in t:
        fail.append("%s: 声明可复用但无 workflow_call 触发器" % fn)

    if "permissions:" not in t:
        fail.append("%s: 缺 permissions 块（最小权限）" % fn)

    if PYPI_TOKEN.search(t):
        fail.append("%s: 引用长期密钥 %s（应使用 Trusted Publishing/OIDC）"
                    % (fn, PYPI_TOKEN.search(t).group(0)))

    for m in used - declared - {"github", "secrets", "env", "job", "steps", "runner", "matrix"}:
        fail.append("%s: inputs.%s 被引用但未声明" % (fn, m))

    # run 块中的 Python format 占位符
    # 注意：PowerShell 的 "{0} {1}" -f $x 是合法格式化语法（windows-determinism 在用），
    # 真正的故障签名是 Python 的 .format( —— 只判这个，避免误伤合法 PowerShell。
    # 匹配须容许 "- run:"（首版正则漏了短横线，导致 .format 探针漏判）。
    in_run = False
    for l in ls:
        if re.match(r"\s*-?\s*run:\s*[|>]", l):
            in_run = True
            continue
        if in_run and not l.startswith(" "):
            in_run = False
        if in_run and ".format(" in l:
            for mm in FMT_PLACEHOLDER.finditer(l):
                fail.append("%s: run 块含 Python .format() -> %s" % (fn, l.strip()[:90]))

    # 每个 job 必须有 steps:（只看 jobs: 块内；on: 下的触发键同为两格缩进，
    # 首版校验器曾把 push:/workflow_call: 误判成 job）
    jobs_at = t.find("\njobs:")
    if jobs_at >= 0:
        seg = t[jobs_at:]
        nxt = re.search(r"^\S", seg, re.M)
        seg = seg[:nxt.start()] if nxt else seg
        for m in re.finditer(r"^  ([a-z0-9_-]+):\s*$", seg, re.M):
            job = m.group(1)
            body = seg[m.end():]
            jnxt = re.search(r"^  [a-z0-9_-]+:\s*$", body, re.M)
            body = body[:jnxt.start()] if jnxt else body
            if "steps:" not in body:
                fail.append("%s: job %s 无 steps" % (fn, job))

    print("  %-28s reusable=%-5s inputs=%s" % (fn, reusable, sorted(used) or "-"))

print()
if fail:
    print("FAIL %d 项：" % len(fail))
    for f in fail:
        print("  -", f)
    sys.exit(1)
print("全部判据通过")
