# 基于开源大模型的家乡美食地图——湖南娄底·双峰县

课程考试题 3 完整工程项目：采集并核验湖南娄底·双峰县 13 道地方风味与门店/产区数据，基于**本地开源模型（Ollama `bge-m3` + `qwen2.5:7b`）**实现融合“口味向量相似度 + 性价比 + 本土烟火气”的个性化推荐，生成可离线交互的美食地图与双峰寻味路线，并完成幻觉风险定量对照实验。

- **截止时间**：`2027-01-05 09:35`
- **合规约束**：优先本地开源模型；门店地址与人均价格多源核验并诚实标注待实探；无私人隐私字段；原始截图已通过 `.gitignore` 隔离，仅课程研究使用。

## 目录结构

```text
hometown-food-map/
├── douyin_materials/          # 抖音美食图文原始素材（images/ 已加入 .gitignore）
│   ├── images/                # 13 张双峰风味图文截图
│   └── notes.md               # 正文文案与素材来源记录
├── data/                      # 清洗、核验、脱敏后的数据集
│   ├── food_catalog_13.csv    # 13 道双峰地方风味/特产图鉴
│   ├── food_dataset.csv       # 13 条正式核验数据集（含家乡原点杏子铺镇/实体门店/产区/家常乡宴）
│   ├── candidate_stores_to_verify.csv  # 初筛候选表（归档备查）
│   ├── food_dataset_schema.json
│   └── verification_log.md    # 核验纠偏日志（含灿豆腐/贤童街真实案例）
├── gemini_handoff/            # 多模态信息提取协作交接区
│   ├── HANDOFF.md
│   └── outputs/douyin_extracted.json
├── src/
│   ├── recommend.py           # bge-m3 向量嵌入 + 三维度打分 + qwen2.5:7b 人文解说
│   ├── build_map.py           # Folium 交互式双峰美食地图与两条寻味路线
│   └── app.py                 # Streamlit 交互式 Web 演示界面（拓展）
├── experiments/
│   ├── hallucination_eval.py  # 对照组 A（无核验直出）vs 实验组 B（RAG 核验）
│   ├── eval_results.json      # 实验原始记录
│   └── eval_summary.md        # 定量对比结果表
├── outputs/
│   ├── shuangfeng_food_map.html      # 交互式双峰美食地图（图文与数据离线内嵌，底图联网加载）
│   ├── recommendation_demo.md / .json
│   ├── hallucination_comparison.png  # 幻觉风险对照柱状图
│   └── score_breakdown.png           # Top-5 三维度得分构成图
├── report/
│   └── experiment_report.md   # 完整实验报告与参考文献
└── requirements.txt
```

## 快速运行

1. **确保本地 Ollama 已启动并加载 `bge-m3` 与 `qwen2.5:7b`**（模型统一位于 `E:\OllamaModels`）：
   ```powershell
   $env:OLLAMA_MODELS = "E:\OllamaModels"
   ollama list
   ```
2. **安装依赖**（项目已配好 `.venv`）：
   ```powershell
   .\.venv\Scripts\pip install -r requirements.txt
   ```
3. **运行推荐引擎**：
   ```powershell
   .\.venv\Scripts\python src\recommend.py --query "喜欢香辣下饭、筋道米粉和老味道" --budget 55 --save
   ```
4. **重新生成交互式双峰美食地图**：
   ```powershell
   .\.venv\Scripts\python src\build_map.py
   ```
   用浏览器直接双击打开 `outputs\shuangfeng_food_map.html` 即可查看（点位、菜品图与 13 道风味图鉴离线内嵌，高德中文底图需联网加载）。
5. **运行幻觉风险对照实验**：
   ```powershell
   .\.venv\Scripts\python experiments\hallucination_eval.py
   ```
6. **启动 Streamlit 交互网页（拓展演示）**：
   ```powershell
   .\.venv\Scripts\streamlit run src\app.py
   ```

## 评分点对应表（100 + 可选 10）

| 评分模块 | 分值 | 对应产出 |
| :--- | :---: | :--- |
| 数据采集、清洗与人工核验 | 20 | `data/food_catalog_13.csv`、`data/food_dataset.csv`、`data/verification_log.md` |
| 向量嵌入 + 个性化口味推荐 | 35 | `src/recommend.py`、`outputs/recommendation_demo.md`、`outputs/score_breakdown.png` |
| 可视化美食地图与人文介绍 | 25 | `src/build_map.py`、`outputs/shuangfeng_food_map.html` |
| 幻觉风险评估与校验方案 | 20 | `experiments/hallucination_eval.py`、`experiments/eval_summary.md`、`outputs/hallucination_comparison.png`、`report/experiment_report.md` |
| 拓展（可选） | +10 | `src/app.py`（Streamlit 实时调权交互界面 + 双峰四镇路线 + 反网红家常乡宴分类） |
