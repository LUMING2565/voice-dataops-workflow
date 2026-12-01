# VoiceDataOps

**AI Speech Data Production & Evaluation Platform**

一个以中文为主的 Streamlit 作品集 Demo，展示语音数据需求、音频处理、标注复核、质检、ASR 评测和数据回流。所有商业参数与模拟项目均为虚构；不代表真实客户、合同、模型推理或交付成果。

- 在线 Demo：[VoiceDataOps 在线体验](https://odyikswugytqhxynr945eg.streamlit.app/)。
- GitHub：[voice-dataops-workflow](https://github.com/LUMING2565/voice-dataops-workflow)。
- 本地产品截图（模拟数据）：

![Dashboard](docs/screenshots/dashboard.jpg)

## 在线体验

访客无需登录或 API Key。默认项目为模拟的河南中原官话 ASR 项目，包含 100 条无录音元数据、10 小时模拟时长及模拟业务样例。可浏览数据与流程、上传短测试音频、运行真实音频分析和 VAD、人工编辑/复核、执行 CER/WER 及导出报告。模拟文本评测是对虚构文本对的计算，并非模型推理。请勿上传敏感、私人或无授权数据。

每个会话使用独立临时目录保存 SQLite 和音频；刷新、断线或服务重启可能丢失结果。文件和数据库位于服务端临时磁盘，不是对抗恶意服务器管理员的安全沙箱；也没有确定性超时清理或持久化承诺。

## 功能与技术

| 模块 | 当前能力 |
| --- | --- |
| 项目及费用 | 需求表单、规则建议、可配置演示费率与产能计算 |
| 音频 | 文件质检、播放、波形频谱、能量 VAD、声学参数；VAD 并非句子或说话人边界 |
| 标注及质检 | 人工编辑、复核、质检记录与抽样；缺乏金标准的指标不编造 |
| 评测及回流 | 真实 CER/WER 编辑距离、单次 TTS 人工评分、人工记录 Bad Case 和版本 |
| SOP 知识库 | TXT/Markdown/DOCX/文本 PDF 解析、版本、关键词检索和原文来源；扫描 PDF 不支持 OCR |
| 报告 | 下载 Markdown 交付报告及 CSV，人工核验后使用 |

技术：Python、Streamlit、SQLite、Pandas、NumPy、Plotly、librosa、soundfile。SQLAlchemy/Pydantic 当前为扩展依赖，数据库使用 Python sqlite3。强制对齐、说话人分离、ASR/TTS/LLM 模型推理、共振峰、自动回流训练和生产级权限尚未实现；无 API Key 时无需配置且不会伪造推理结果。公开 Demo 不提供自定义本地路径的语义模型加载。

## 业务流程与架构

需求 → 估价 → 音频导入与切分 → 参数与标注 → 人工复核与质检 → 模型评测 → Bad Case 回流 → 报告。业务逻辑通过 Streamlit 接入，SQLite 和音频文件属于当前临时会话，模型接口未接入。详见 [系统架构](docs/ARCHITECTURE.md)、[Workflow](docs/WORKFLOW.md)、[PRD](docs/PRD.md)、[使用说明](docs/USER_GUIDE.md) 与 [原始项目审查](docs/PROJECT_AUDIT.md)。

## 本地运行

推荐 Python 3.11，安装 FFmpeg / libsndfile 可改善格式支持（具体 MP3 解码依赖 libsndfile 版本）：

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
pytest -q
```

Docker：`docker compose up --build`，打开 `http://localhost:8501`。容器内用户数据是临时数据，重启可能丢失。

## GitHub 发布（手动）

1. 检查将要提交的文件：不要包含音频、SQLite 数据库、`.env`、`.streamlit/secrets.toml`、截图中的私人信息或其他敏感内容。
2. 在 GitHub 手动创建名为 `voice-dataops-workflow` 的空仓库并选择可见性。按照 GitHub 页面提供的命令在本地初始化 Git、提交并添加远程地址；确认文件后推送。不要把私有客户素材放进公开仓库。
3. 在 README 中填入真实仓库链接及实际截图；尚未部署时保留 Demo 链接占位。

## 部署到 Streamlit Community Cloud（手动）

1. 前往 [Streamlit Community Cloud](https://share.streamlit.io/)，使用 GitHub 登录并按提示授权；部署者须有该仓库的管理员权限。
2. 选择 **Create app** → **Yup, I have an app**，选择仓库和分支，入口填写 `app.py`。
3. 在 Advanced settings 选择与本地验证一致的 Python（建议 3.11）；默认 Demo 不需要 secrets。不要提交或展示 API Key。若未来接入真实服务，使用 [Community Cloud secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)。
4. 点击 Deploy，查看构建日志，等待启动并实际测试。构建依据仓库根目录 `requirements.txt`，Linux 系统依赖来自 `packages.txt`；Dockerfile 仅用于自行构建容器。
5. 验证匿名访问、模拟标识、音频上传限制、会话隔离、质检、评测和报告后，再将平台分配的真实 HTTPS 地址填入 README 和简历。部署失败应查看日志；不要宣传未验证的上线结果。

文档依据 Streamlit 官方的 [部署步骤](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)、[依赖说明](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) 与 [GitHub 连接要求](https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account)。

## 后续规划

在审慎设计权限与隔离后，增加 PostgreSQL、私有对象存储、语音模型适配、双标与金标准、一致性分析、异步任务、完整数据集快照和生产级监控。上述均为规划，当前不应视为已交付。
