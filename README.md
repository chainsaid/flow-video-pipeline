# flow-video-pipeline

Google Flow 网页生成 + Tela RelayVSR 本地超分流水线。

## 依赖

```bash
python3 -m pip install --user -r requirements.txt
```

要求当前 Chrome 已通过 CDP 暴露在 `http://localhost:29229`，并且已登录 Google Flow。Tela 二进制默认为 `$HOME/.local/bin/tela`，模型默认为 `$HOME/.tela/models`。

## 只生成视频

默认最高质量参数：Omni 1.2 Flash、720p、15 秒、16:9、x1。

```bash
python3 generate_flow_video.py "一只玻璃海豚跃出夕阳下的海面，电影感" \
  -o output/dolphin-flow.mp4
```

## 生成并超分

```bash
python3 run_pipeline.py "一只玻璃海豚跃出夕阳下的海面，电影感" \
  --name dolphin --upscale x2 --vram-budget 10gb
```

不跑超分：

```bash
python3 run_pipeline.py "提示词" --upscale none
```

## 单独超分

```bash
./upscale.sh input.mp4 output.mp4 x2 10gb
./upscale.sh input.mp4 output.mp4 x4 10gb
```

下载 RelayVSR 模型：

```bash
./download_models.sh
```

Tesla T4 上重建 Tela：

```bash
./build_tela_t4.sh
```

## Flow 项目

脚本默认使用当前账号里的自动化项目作为工作区。可以换项目：

```bash
python3 run_pipeline.py "提示词" --project-url "https://flow.google.com/project/<id>"
```

也可以用环境变量：

```bash
export FLOW_PROJECT_URL="https://flow.google.com/project/<id>"
export FLOW_CDP_URL="http://localhost:29229"
```

注意：Flow 生成会消耗账号点数；脚本默认 15 秒 720p，界面显示为 60 点数。
