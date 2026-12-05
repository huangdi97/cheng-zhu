# 成竹 Chengzhu

面向技术面试的本地桌面助手：把面试官与候选人两路语音实时转写，结合你的简历与本地知识库，在悬浮窗里给出可照着说的答案与追问预判。

> 合规边界：本工具只用于保护你自己的屏幕共享不被误露、并在面试中辅助组织回答；**不规避监考、不对抗第三方安全机制、不宣称"不可检测"**。

---

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-284B63" alt="License" />
  <img src="https://img.shields.io/badge/python-3.10+-2A9D8F" alt="Python" />
  <img src="https://img.shields.io/badge/node-22.12%2B-E76F51" alt="Node" />
  <img src="https://img.shields.io/badge/react-18-264653" alt="React" />
  <img src="https://img.shields.io/badge/fastapi-WebSocket%20Streaming-F4A261" alt="FastAPI" />
  <img src="https://img.shields.io/badge/desktop-Electron-6D597A" alt="Electron" />
</p>

## 界面一览

<p align="center">
  <img src="docs/screenshots/action-home.png" alt="Action Home：下一场、下一步重点与待处理事项" width="100%" />
  <br />
  <sub>Action Home · 从「下一个目标」开始，而不是从「打开实时辅助」开始</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/goal-room.png" alt="Goal Room：围绕一个公司与岗位持续准备" /></td>
    <td width="50%"><img src="docs/screenshots/practice.png" alt="Practice：轮次、面试官、难度与题目来源" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Goal Room · Next Focus / 下一场 / 进展趋势</sub></td>
    <td align="center"><sub>Practice · Persona / Difficulty / Question Source</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/live-fast-cue.png" alt="Live：Question → Fast Cue → Source/Warning" /></td>
    <td width="50%"><img src="docs/screenshots/reflection.png" alt="Reflection：把本场转成下一步行动" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Live · 当前问题与 Fast Cue 保持视觉权威</sub></td>
    <td align="center"><sub>Reflection · 下一步 / Pin / 待确认事实 / Story 机会</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="33%"><img src="docs/screenshots/preflight.png" alt="Preflight：冻结本场上下文与策略" /></td>
    <td width="33%"><img src="docs/screenshots/command-palette.png" alt="Ctrl+K 命令面板" /></td>
    <td width="34%"><img src="docs/screenshots/goal-prepare-390.png" alt="窄屏 390px 布局" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Preflight</sub></td>
    <td align="center"><sub>Command Palette (Ctrl+K)</sub></td>
    <td align="center"><sub>390px 窄屏</sub></td>
  </tr>
</table>

<sub>以上截图来自 packaged runtime evidence。历史素材（`assist-demo.*`、`assist-mode.png`、`knowledge-map.png`、`resume-optimizer.png`）仅作存档，不再代表当前界面；更多说明见 [docs/screenshots/README.md](docs/screenshots/README.md)。</sub>

## 30 秒跑起来

```bat
启动.bat
```

等价于：

```bash
python start.py            # 起后端（默认 127.0.0.1:18080），必要时再构建前端
```

打包版直接双击 `Chengzhu.exe`（见下方「构建」）。

## 它由什么组成

| 层 | 技术 | 位置 | 说明 |
|---|---|---|---|
| 后端 | FastAPI + SQLite | `backend/` | 转写、理解/路由、检索、答案生成、知识库索引 |
| 前端 | React + Vite | `frontend/` | 工作台与实时驾驶舱，构建产物 `frontend/dist` |
| 桌面 | Electron | `desktop/` | 主窗口 + 透明悬浮窗、共享隐私、全局快捷键、托盘 |
| 侧车 | PyInstaller | `build/sidecar/` | 打包版把后端冻结成单个 `chengzhu-backend.exe` |

数据都在本机：`backend/data/`（简历、复盘、知识库）与 Electron 的 `%APPDATA%\Chengzhu`。

## 你会用到的东西

- **简历**：粘贴或上传后作为事实来源参与回答；长简历按章节等比例取样，不再只取开头。
- **知识库**：`设置 → 知识库` 上传 `.md / .txt / .docx / .pdf`，自动切片进 FTS5 索引；回答时按当前问题检索 top-k 片段注入（实现见 `backend/services/kb/`、`backend/services/kb/resume.py`）。
- **本地语音识别**：`设置 → 语音 → 本地语音识别` 一键下载（约 78 MB），装完即可离线转写；组件被进程占用时需退出应用后再卸载。
- **共享隐私**：`设置 → 隐私`，开启后向系统申请把窗口排除在受支持的屏幕共享/录制之外（best-effort）。最稳妥的做法仍是**只共享单个窗口/标签**。

## 开发与验证

```bash
# 后端测试
cd backend && python -m pytest -q

# 前端构建
cd frontend && npm ci && npm run build

# 打包侧车（PyInstaller）
python scripts/build_sidecar.py --python <python3.11+>
# 国内网络建议：set PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
```

打包（Electron + NSIS）：

```bash
cd desktop && npx electron-builder --win nsis zip --x64 --publish never
# 产物默认在 ../dist/desktop（Chengzhu-Setup-x64.exe / Chengzhu-Portable-x64.zip）
```

验收证据（截图、smoke、release 记录）见 `reports/`；架构决策见 `docs/architecture/`。

## 目录导航

```
backend/          FastAPI 服务：api/(路由) services/(stt, kb, llm, intelligence) storage/
frontend/         React 工作台，构建到 frontend/dist
desktop/          Electron 主进程/预加载/悬浮窗/共享隐私
scripts/          构建与运维脚本（build_sidecar.py、packaged_smoke.py …）
packaging/        PyInstaller spec
docs/             架构与发布文档
reports/          验收报告与证据
artifacts/        小体积产物与清单
```

## 常见问题

| 现象 | 处理 |
|---|---|
| 端口被占用 | 后端默认 `18080`，启动时会自动挑空闲端口，见应用日志 |
| 提示「本地语音识别组件尚未安装」 | 设置里一键下载约 78 MB；或改用外部流式 ASR |
| 组件卸载失败 / 提示被占用 | 语音运行时 DLL 被占用：退出成竹后重新打开再卸载 |
| 安装包被 SmartScreen 拦 | 当前构建未签名：更多信息 → 仍要运行 |
| 安装/启动到**含中文的目录**后打不开 | 已知缺陷：打包版在非 ASCII 路径下主进程起不来，请先装到纯英文路径 |

## 许可

见 `LICENSE`；第三方组件见 `THIRD_PARTY_NOTICES.md`。
