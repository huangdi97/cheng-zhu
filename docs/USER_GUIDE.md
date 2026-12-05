# 使用手册

> 由 4 篇分立文档合并（原文件已归档到 E:\chengzhu-repo-archive-20261205\docs）。

---

## 配置说明

# 配置说明

配置文件位于 `backend/config.json`。首次运行前需从模板复制：

```bash
cp backend/config.example.json backend/config.json
```

> ⚠️ `config.json` 包含 API Key 等敏感信息，已加入 `.gitignore`，**不会被提交到 Git**。仓库中只有 `config.example.json` 模板。

## 配置项概览

| 类别 | 说明 | 详细文档 |
|------|------|----------|
| 大模型 (LLM) | models、active_model、temperature、max_tokens、think_mode | [API 密钥与模型](./API密钥与模型.md) |
| 语音识别 (STT) | stt_provider、whisper 模型、豆包 ASR、通用 ASR 配置 | [豆包语音识别](./豆包语音识别.md)、下方简要说明 |
| 学习相关 | position、language | — |
| 语音检测 (VAD) | auto_detect、silence_threshold、silence_duration | — |

## 完整字段说明

```jsonc
{
  // ── 大模型配置 ────────────────────────────────────
  "models": [ { "name", "api_base_url", "api_key", "model", "supports_think", "supports_vision" } ],
  "active_model": 0,
  "temperature": 0.7,
  "max_tokens": 4096,
  "think_mode": false,

  // ── 语音识别 ──────────────────────────────────────
  "stt_provider": "whisper",        // "whisper" | "doubao" | "generic"
  "whisper_model": "base",          // tiny/base/small/medium/large-v3
  "whisper_language": "zh",
  // 豆包 ASR（仅当 stt_provider 为 doubao 时使用，见 docs/豆包语音识别.md）
  "doubao_stt_app_id": "",
  "doubao_stt_access_token": "",
  "doubao_stt_resource_id": "volc.seedasr.sauc.duration",
  "doubao_stt_boosting_table_id": "",
  // 通用 ASR（仅当 stt_provider 为 generic 时使用）
  "generic_stt_api_base_url": "https://api.example.com/v1",
  "generic_stt_api_key": "",
  "generic_stt_model": "whisper-1",
  // 候选人麦克风 ASR：可选辅助链路，只用于追问上下文，不触发自动答题
  "candidate_asr_enabled": false,
  "candidate_stt_provider": "whisper",
  "candidate_whisper_model": "",
  "candidate_whisper_language": "",
  "candidate_remote_stt_enabled": false, // UI 中选择豆包/通用 ASR 时会自动写为 true
  "candidate_context_enabled": true,
  "candidate_context_wait_ms": 200,
  "candidate_context_max_chars": 900,
  "candidate_context_min_chars": 6,
  "candidate_streaming_asr_enabled": true,
  "candidate_streaming_asr_interval_ms": 400,

  // ── 学习配置 ──────────────────────────────────────
  "position": "后端开发",
  "language": "Python",

  // ── 语音检测 (VAD) ───────────────────────────────
  "auto_detect": true,
  "silence_threshold": 0.01,
  "silence_duration": 2.0
}
```

- **实时辅助语音链路**：
  - `stt_provider` 是主链路，识别「会议音频 / 面试官声音」。识别到问题后会触发自动答题。
  - `candidate_asr_enabled` 是辅助链路开关，读取「我的麦克风」。这一路只记录候选人真实回答，服务下一轮问题上下文；不会触发自动答题。
  - `candidate_stt_provider=whisper` 表示候选人麦克风本地识别，不产生远程 ASR 成本；选择 `doubao` 或 `generic` 表示候选人麦克风也走云端，会产生额外 ASR 调用成本。
  - `candidate_context_enabled=true` 时，下一轮问题会携带上一轮候选人真实口述作为背景。若系统判断为追问，真实口述强优先；若不是追问，只作为可忽略背景，避免把无关问题强行关联。
  - `candidate_context_enabled=false` 时，即使麦克风有转写，也按旧逻辑只参考助手上一轮建议答案。
  - `candidate_streaming_asr_enabled=true` 时，本地 Whisper 会“边听边写”：先把已识别到的内容写入上下文，面试官提下一题时可直接使用已有内容；停顿后再用完整结果覆盖。云端候选人 ASR 不做预转写，避免反复调用计费。
  - `candidate_context_wait_ms` 是兜底等待。边听边写已经会提前写入上下文；这个只是在你刚说完、最后一句还没写进去时，下一题生成前最多再等一下。设为 0 表示不等。
  - `candidate_remote_stt_enabled` 是后端成本保护字段。设置页会在选择候选人云端 ASR 时自动处理，通常不需要手写。
- **语音识别配置**：通用 ASR 需要填写兼容 OpenAI `/audio/transcriptions` 的 Base URL、API Key 和模型名；豆包配置见 [豆包语音识别](./豆包语音识别.md)。
- **大模型**：各厂商 API Key 申请与示例见 [API 密钥与模型](./API密钥与模型.md)。

## 前端直连与鉴权

- 默认推荐同源访问：桌面端、后端静态页面，或 Vite 开发代理 `/api`、`/ws` 到后端。本地直接 `uvicorn` 开发时默认不启用鉴权。
- `python start.py --mode network` 会自动开启 LAN 鉴权；也可以手动设置 `IA_AUTH_ENABLE=1` 或 `IA_AUTH_TOKEN` 开启。`IA_AUTH_DISABLE=1` 会强制关闭。
- 后端默认只允许同端口 loopback origin 跨源访问。若你让单独前端地址直连后端，需要显式设置 `IA_CORS_REGEX`，例如允许本机 Vite：

```bash
IA_CORS_REGEX='^http://localhost:5173$'
```

- 开启鉴权时，非同源或局域网请求必须携带 token：HTTP 使用 `Authorization: Bearer <token>`，WebSocket/扫码 URL 可用 `?token=<token>`。
- 如果看到浏览器 CORS 报错或接口返回 401，优先检查是否走了 Vite proxy / 同源入口；确需直连时再配置 `IA_CORS_REGEX` 和 token。

---

## API密钥与模型

# API 密钥与模型配置

本助手使用 **OpenAI 兼容** 的 Chat Completions API，任一兼容该格式的服务均可接入。

## 配置多个模型

在 `backend/config.json` 的 `models` 数组中添加多个模型，界面顶部会出现下拉选择器，可实时切换。`active_model` 为默认选中的下标（从 0 开始）。

```json
{
  "models": [
    { "name": "GPT-4o", "api_base_url": "...", "api_key": "...", "model": "gpt-4o", "supports_think": false, "supports_vision": true },
    { "name": "DeepSeek", "api_base_url": "...", "api_key": "...", "model": "deepseek-chat", "supports_think": true, "supports_vision": false }
  ],
  "active_model": 0
}
```

- `supports_vision: true`：支持截图识题，选择器中会显示 👁
- `supports_think: true`：可启用 Think 深度思考模式

---

## 各厂商配置示例

### OpenAI (GPT-4o / GPT-4o-mini)

- **API Key**：[https://platform.openai.com/api-keys](https://platform.openai.com/api-keys)

```json
{
  "name": "GPT-4o",
  "api_base_url": "https://api.openai.com/v1",
  "api_key": "sk-proj-xxxxxxxxxxxx",
  "model": "gpt-4o",
  "supports_think": false,
  "supports_vision": true
}
```

### DeepSeek (V3 / R1)

- **API Key**：[https://platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys)

```json
{
  "name": "DeepSeek-V3",
  "api_base_url": "https://api.deepseek.com",
  "api_key": "sk-xxxxxxxxxxxx",
  "model": "deepseek-chat",
  "supports_think": true,
  "supports_vision": false
}
```

### 通义千问 (Qwen)

- **API Key**：[https://dashscope.console.aliyun.com/apiKey](https://dashscope.console.aliyun.com/apiKey)

```json
{
  "name": "Qwen-Plus",
  "api_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
  "api_key": "sk-xxxxxxxxxxxx",
  "model": "qwen-plus",
  "supports_think": false,
  "supports_vision": true
}
```

### 智谱 GLM

- **API Key**：[智谱 AI 开放平台](https://www.bigmodel.cn/)（免费注册即送 token）

```json
{
  "name": "GLM-4.7-Flash",
  "api_base_url": "https://open.bigmodel.cn/api/paas/v4",
  "api_key": "your-zhipu-api-key",
  "model": "GLM-4.7-Flash",
  "supports_think": false,
  "supports_vision": false
}
```

多模态可用 `GLM-4.6V-Flash`，设置 `"supports_vision": true`。

### 本地部署 (Ollama)

无需 API Key，先在本机运行：`ollama serve`

```json
{
  "name": "Ollama-Qwen",
  "api_base_url": "http://localhost:11434/v1",
  "api_key": "ollama",
  "model": "qwen2.5:14b",
  "supports_think": false,
  "supports_vision": false
}
```

### Claude（通过第三方兼容 API）

需使用兼容 OpenAI 格式的 Claude 代理服务，按服务商要求填写 `api_base_url` 和 `api_key`。

```json
{
  "name": "Claude-3.5-Sonnet",
  "api_base_url": "https://your-claude-proxy.com/v1",
  "api_key": "sk-xxxxxxxxxxxx",
  "model": "claude-3-5-sonnet-20241022",
  "supports_think": false,
  "supports_vision": true
}
```

---

## 音频配置

# 音频配置

本助手可捕获 **系统音频**（如在线会议中对方的声音）或 **麦克风**。不同系统配置方式不同。

---

## macOS — BlackHole 虚拟音频设备

macOS 不允许直接录制系统输出，需要借助 **BlackHole** 虚拟音频设备。

### 1. 安装 BlackHole

```bash
brew install blackhole-2ch
```

若无 Homebrew，先安装：[https://brew.sh](https://brew.sh)

### 2. 创建多输出设备

1. 打开 **音频 MIDI 设置**（Spotlight 搜索 "Audio MIDI Setup"）。
2. 左下角 **+** → **创建多输出设备**。
3. 右侧勾选：✅ 你的扬声器/耳机 + ✅ **BlackHole 2ch**。
4. 将 **主设备** 设为扬声器，勾选 BlackHole 的「漂移校正」。

### 3. 设置系统输出

系统设置 → 声音 → 输出 → 选择刚创建的 **多输出设备**。

### 4. 在工具中选择设备

在助手的音频设备下拉框中选择 **BlackHole 2ch**（设备列表中带 ⟳ 标记、归类在「系统音频」下）。

> 使用结束后，回到 系统设置 → 声音 → 输出 改回原来的扬声器即可。  
> 详细图文：[macOS 使用 BlackHole 录制系统声音](https://zhuanlan.zhihu.com/p/667430079)

---

## Windows — 系统音频采集

### 方式一（推荐）：soundcard WASAPI

安装 `soundcard` 后，设备列表会出现带 **★ (系统音频)** 标记的 WASAPI 设备，音质更好，无需立体声混音：

```bash
pip install soundcard
```

启动后在设备下拉框中选择带 ★ 标记的设备即可。

若链路检测提示「捕获音量过低」，通常是选到了非当前播放声音的输出设备；请优先选择带 ★ 的当前系统输出设备，并确认浏览器/会议软件声音确实从该设备播放。

### 方式二：立体声混音 (Stereo Mix)

若无法使用 `soundcard`，可尝试启用系统自带的「立体声混音」。部分声卡驱动不提供 Stereo Mix，找不到时请继续使用上面的 soundcard WASAPI 方案：

1. 右键系统托盘 🔊 音量图标 → **声音设置** → **更多声音设置**。
2. 切换到 **录制** 选项卡 → 右键空白处 → **显示已禁用的设备**。
3. 找到 **立体声混音（Stereo Mix）** → 右键 → **启用**。
4. 在助手设备列表中选择它。

---

## 豆包语音识别

# 豆包语音识别 (ASR)

除本地 **Whisper** 外，本助手支持使用 **火山引擎豆包流式语音识别（小时版）** 作为 STT 引擎。豆包 ASR 需在火山引擎控制台开通，并在 `backend/config.json` 中配置，**界面仅提供「识别引擎」切换（Whisper / 豆包），不展示密钥输入框**。

## 1. 开通与获取密钥

### 新版控制台（推荐）

1. 打开 [火山引擎 - 豆包语音 - 新版控制台](https://console.volcengine.com/speech/new/setting/apikeys) ，按指引开通「豆包流式语音识别模型 1.0 小时版」。
2. 在 **API Key 管理** 页面创建 API Key，复制生成的 **API Key**（UUID 格式）。
3. 新版控制台鉴权只需要一个 `X-Api-Key` header，无需 App ID 和 Access Token。

### 旧版控制台

1. 打开 [火山引擎 - 豆包语音识别](https://www.volcengine.com/docs/6561/1354869) 文档，按指引开通。
2. 在控制台创建应用，获取：
   - **App ID**（用于请求头 `X-Api-App-Key`）
   - **Access Token**（用于 `X-Api-Access-Key`）
3. 确认该应用已开通对应资源 ID（小时版或并发版）。

## 2. 配置文件

在 `backend/config.json` 中填写（仅当 `stt_provider` 为 `"doubao"` 时生效）：

### 新版控制台（推荐）

```json
{
  "stt_provider": "doubao",
  "doubao_stt_api_key": "你的API Key",
  "doubao_stt_resource_id": "volc.bigasr.sauc.duration",
  "doubao_stt_boosting_table_id": ""
}
```

- `doubao_stt_api_key`：新版控制台生成的 API Key（UUID 格式）。**填了此项后，App ID 和 Access Token 将被忽略**。
- `doubao_stt_resource_id`：
  - 豆包流式语音识别模型 1.0 小时版：`volc.bigasr.sauc.duration`
  - 豆包流式语音识别模型 1.0 并发版：`volc.bigasr.sauc.concurrent`
  - 豆包流式语音识别模型 2.0 小时版：`volc.seedasr.sauc.duration`
  - 豆包流式语音识别模型 2.0 并发版：`volc.seedasr.sauc.concurrent`

### 旧版控制台

```json
{
  "stt_provider": "doubao",
  "doubao_stt_app_id": "你的App ID",
  "doubao_stt_access_token": "你的Access Token",
  "doubao_stt_resource_id": "volc.seedasr.sauc.duration",
  "doubao_stt_boosting_table_id": ""
}
```

- `doubao_stt_boosting_table_id`：可选。若在控制台创建了热词表，将热词表 ID 填在此处，可提升专业术语识别率。

## 3. 热词表（可选）

项目提供 **[docs/stt/doubao_hotwords_面试技术词表.txt](./stt/doubao_hotwords_面试技术词表.txt)**，内含常见技术词（中英文）。上传为热词表后可减少专有名词识别错误。说明摘要见 [docs/stt/README.md](./stt/README.md)。

**格式要求**：每行一个词，**不要权重、不要特殊符号**；仅字母/数字/中文，UTF-8 编码。

**上传步骤**：

1. 打开 [火山引擎 - 豆包语音 - 自学习平台 - 热词管理](https://console.volcengine.com/speech/hotword)。
2. 点击「添加热词文件」，输入名称（如：面试技术词表）。
3. 上传上述 `docs/stt/` 下的词表文件，或复制其内容粘贴。
4. 提交后，在列表中复制该词表对应的 **热词 ID**。
5. 在 `config.json` 中设置 `doubao_stt_boosting_table_id` 为上述 ID。

不填 `doubao_stt_boosting_table_id` 则不使用热词表，ASR 仍可正常使用。

## 4. 界面操作

在 **设置 → 语音识别引擎** 中选择 **「豆包（API）」** 即可切换。豆包相关密钥与热词 ID 均在 `config.json` 中配置，无需在界面填写。

