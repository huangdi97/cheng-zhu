# Chengzhu V2 — Production Candidate Baseline（真实状态核验）

Round: `feat/chengzhu-v2-production-candidate-convergence`
Audit date: 2026-12-05（本机时间）
Author role: Principal Engineer / QA Lead（自动代理执行，人工签署项未代签）

本文件只记录**本轮核验到的事实**。历史指令里的 SHA 仅作为对照，不作为结论。

---

## 1. Repository Truth

| 项目 | 值 | 来源 |
| --- | --- | --- |
| Working repository | `E:\AI\面试助手`（既有工作副本，未重置、未覆盖） | 本机 |
| 本轮隔离工作树 | `E:\AI\面试助手\.runtime\pc-wt` | `git worktree add` |
| Working branch | `feat/chengzhu-v2-production-candidate-convergence` | 工作树 HEAD |
| Base commit (initial HEAD of this branch) | `1700342684666ff189c7066b5575ca9bdf208384` | `git rev-parse HEAD` |
| `origin/main` | `1700342684666ff189c7066b5575ca9bdf208384` | `git rev-parse origin/main` |
| `origin/main`（独立 API 复核） | `1700342684666ff189c7066b5575ca9bdf208384`，committed 2026-10-24T11:43:21Z | `gh api repos/huangdi97/cheng-zhu/branches/main` |
| Open PR | 0 | `gh pr list --state open` |
| Last merged PR | #163 `feat(privacy): protect resume text, report exposure, and stop pretending about macOS`（2026-10-24T11:37:22Z） | `gh pr list --state merged` |
| Main CI（该 SHA） | run `40091037886` success，10 jobs | `gh run list --branch main` |

### 1.1 CI 的实际 job 与结论（run 40091037886，main@1700342）

```
desktop            success
backend            success
dependency-security success
frontend           success
hva                success
e2e-playwright     success
e2e-visual         success
e2e-smoke          success
packaged-smoke     success
ci-gate            success
```

### 1.2 Release / Tag

| 项目 | 值 |
| --- | --- |
| Public stable | `v1.4.2`（target `ce72eb4068408fd22be8eb421503e7b1b59dc856`，2026-10-06） |
| Public prerelease | `v2.0.0-beta.10`（2026-10-17T07:30:57Z） |
| beta.10 tag object | `a6a673326f64e1b6b78e06992e1e2a196bab9076`（commit） |
| 与 main 关系 | main = beta.10 + 后续 20 commits（beta.10 不是 main 的祖先判断未单独重跑，见 §6 说明） |
| `.github/RELEASE_HOLD` | **不存在** |

### 1.3 版本与发布通道

`python scripts/check_release_version.py`（在本轮工作树执行，exit 0）：

```json
{"ok": true, "version": "2.0.0-beta.10", "release_channel": "PRERELEASE",
 "versions": {"frontend": "2.0.0-beta.10", "desktop": "2.0.0-beta.10",
              "frontend_lock": "2.0.0-beta.10", "frontend_lock_root": "2.0.0-beta.10",
              "desktop_lock": "2.0.0-beta.10", "desktop_lock_root": "2.0.0-beta.10",
              "backend_sidecar": "2.0.0-beta.10"}}
```

结论：**本轮没有任何版本号变更**。这是有意的：`.github/workflows/publish-current-version-on-green-main.yml` 与
`publish-v1.x-on-green-main.yml` 会在 main 变绿后自动发布，因此改动版本号即为不可逆的外部动作。

---

## 2. 本地工作副本的脏状态（已保留，未触碰）

`E:\AI\面试助手`（原工作树，分支 `feat/chengzhu-v1.3-goal-centered-experience`，HEAD `699fafe`）存在用户在先的未提交改动，例如：

```
 D docs/screenshots/assist-demo.gif
 M frontend/e2e/visual.spec.mjs
 M reports/V1_3_V1_4_EXECUTION_CHECKPOINT.md
?? chengzhu-main/            (嵌套克隆，独立分支 feat/ui-conversation-obsidian)
?? artifacts/local-validation/
?? portable-userdata8..16/   …
```

处理方式：

- **未** `reset --hard`、**未** 删除任何未跟踪文件、**未** 清理用户的构建残留。
- 本轮全部工作在独立工作树 `.runtime/pc-wt`（基线与 `origin/main` 完全一致）中进行。
- `.runtime/pc-wt/frontend/node_modules` 与 `.runtime/pc-wt/desktop/node_modules` 使用 junction 指向主工作副本已安装的依赖，避免重复下载；两者均被 `.gitignore` 覆盖。

---

## 3. 既有 worktree 清单（本轮开始时）

```
"E:/AI/面试助手"                        699fafe [feat/chengzhu-v1.3-goal-centered-experience]
"E:/AI/面试助手/.pi/closure-wt"         5c0f19b [chore/v2-local-full-closure-2026-10-11]
"E:/AI/面试助手/.runtime/hva-wt"        a3fd801 [feat/privacy-at-rest-and-selfcheck]
```

本轮新增：`E:/AI/面试助手/.runtime/pc-wt` → `feat/chengzhu-v2-production-candidate-convergence`。

---

## 4. 环境（本轮真实执行环境）

| 项目 | 值 |
| --- | --- |
| OS | Windows（win32, AMD64） |
| Python（backend 运行时） | 3.13.16（`.venv`） |
| Node | v22（`node --version` 供 frontend/desktop 使用） |
| ruff | 0.16.9（`D:\Code\Python\Scripts\ruff.exe`） |
| Playwright 浏览器 | `%LOCALAPPDATA%\ms-playwright`：chromium-1234/1243/1246 已安装 |

### 4.1 环境限制（影响本轮证据范围，必须记录）

1. **`git fetch` 不可用**：本机 git（`D:\Code\Git`）缺少 `git-remote-https` helper，
   `git fetch --all --tags --prune` 失败：
   `git: 'remote-https' is not a git command`。
   因此远端真相改用 `gh api`（已认证 `huangdi97`，scopes: repo/workflow 等）获取：
   main head、全部 branches、releases、tag ref、CI runs 均逐项核对。
   `origin/main` 的本地 ref 与 API 结果一致（`1700342`），所以基线可信。
2. **Python `tempfile` 回落到仓库目录**：本会话中 Python 子进程拿不到 `TMP/TEMP`，
   `tempfile.mkdtemp()` 返回 `E:\AI\面试助手\tmpXXXX`（仓库根目录内）。
   这使 3 个 provenance 测试失败（详见 `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §4），
   属 **ENVIRONMENT_BLOCKER**，同一 SHA 的 Linux CI 该 job 为 success。
3. **主工作副本的 `@esbuild/win32-x64` 缺 `esbuild.exe`**（只有 package.json/README），
   导致 vitest/vite 无法启动。本轮通过 `npm pack @esbuild/win32-x64@0.25.12` 取回官方
   tarball 并补回该二进制（纯增量修复，未改动任何版本声明或锁文件）后，前端测试与构建才可运行。

---

## 5. 本轮基线回归（摘要）

详见 `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md`。要点：

- backend `pytest`：**1523 passed / 3 failed / 4 skipped**（394.56s）；3 个失败为上述环境问题。
- backend `ruff check .`：**All checks passed**。
- backend `py_compile`（CI 同款文件 + 本轮改动文件）：exit 0。
- frontend `tsc -b --noEmit`：exit 0；`vitest run`：**431 passed / 60 files**；
  `vite build`：success（22.91s）；`perf:budget`：**Bundle budget ok**（eager 292.4 kB gz）。
- desktop `node --test *.test.js`：**39 passed**。
- Intelligence strict eval：exact **1.0**、semantic **1.0**、seven-turn exact **1.0**、unsupported_blocked **1.0**。
- R2 mandatory eval：`python -m evals.r2_eval --check` exit 0（heldout exact 0.8333，无 mandatory 失败；
  model_eval = BLOCKED-EXTERNAL）。
- License / third-party notices：`generate_third_party_notices.py --check` exit 0。

---

## 6. 未在本轮重新核验的项（诚实清单）

| 项目 | 原因 |
| --- | --- |
| `git diff --stat HEAD origin/main`（20 commits / 117 files 的细分） | `git fetch` 不可用；`origin/main` ref 与 API head 一致，但历史祖先关系未重算 |
| main 上 20 个 commit 的逐条审阅 | 同上；本轮以工作树内容 + CI 结果为准 |
| 各 worktree 内的未提交状态 | 只列出 worktree 与 HEAD，未逐一检查脏状态（不在本轮范围） |
| Windows 安装包/portable 的真实构建 | 见 `CHENGZHU_V2_RUNTIME_ACCEPTANCE.md` §7（未执行，非声明为通过） |

---

## 7. 本轮改动的文件

```
backend/services/privacy/at_rest.py          （+157 / -18）
backend/services/privacy/exposure.py         （+282 / -58）
backend/tests/test_at_rest.py                （+112）
backend/tests/test_privacy_exposure.py       （+403 / -16）
frontend/src/lib/api.ts                      （+30 / -5）
reports/CHENGZHU_V2_*.md                     （新增 6 份）
```

其中 `exposure.py` 的改动方向是**收紧**：把「两个独立加密字段拼成一个 base64 再判断」改为
「逐字段判定 + 逐字段验证」；把「未知」从「干净」里分出来；把无法读取的库与不存在的库分开。
