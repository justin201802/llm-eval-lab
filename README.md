# LLM Eval Lab

比较 LLM 的写代码、指令跟随、材料理解。首版是 6 道合成校准题，不是正式的 30 题题库或排行榜。支持独立重复运行、固定多轮修订、JSONL 记录与离线 HTML 进度/对比报告。

## 无凭据试跑

要求 Python 3.10+。两条代码题在演示模式标记为跳过，其余四条使用固定的样例答案，不代表模型能力。

```sh
python -m unittest discover -v
python evaluate.py --demo --repeats 2 --out runs/demo
```

打开 `runs/demo/report.html`。报告每题更新并在未完成时自动刷新；终端逐题显示进度。JSONL 另存每题开始、每轮响应、判分及结果。目录必须是新的。

## 测真实模型

```sh
python evaluate.py --endpoint http://127.0.0.1:8000/v1 --model MODEL --repeats 3 --out runs/model
```

使用 OpenAI 兼容的 Chat Completions，远程可通过环境变量 `LLM_API_KEY` 供给凭据。本工具会把题目发给你指定的地址；只使用你信任且授权的端点。对比多个模型时可重复 `--model`（同一端点）。仅记录服务器提供的 token 使用量，不推算费用。API 目前为非流式，不声称有首 token 时延。

可选 `--run-code` 需要先在**专用可丢弃的 Linux 测试 VM**中准备 Docker 和 `python:3.12-alpine`、`node:22-alpine` 镜像。该开关执行模型生成的代码；容器限制只是额外防护，不是安全证明。不要在带生产权限、密钥或敏感数据的机器上运行。当前测试与候选程序同进程，不适合有意作弊的提交；正式题库、评测运行器和验证器需分离，不公开测试不能仅依赖容器挂载。演示模式永不执行候选代码。

## 结果语义

- 三项能力独立计分。每轮通过才算整题通过。报告同时给出通过/可判与可判/已完成；限流、执行未开启、截断等不是通过。
- 原始事件便于复核和重绘。理解题同时核对结论与证据；多轮保留旧约束并逐步判分。
- 公开校准题仅供冒烟；真实回归另建定版题库和盲测题。下一步扩到每轴 10 题，添加版本趋势、质量-耗时图、流式首 token 与重试策略。不要把此首版用于声称模型显著领先。
- 方法参考：[LiveCodeBench](https://github.com/LiveCodeBench/LiveCodeBench)、[SWE-bench](https://www.swebench.com/original)、[IFEval](https://arxiv.org/abs/2311.07911)、[LongBench v2](https://longbench2.github.io/)。
