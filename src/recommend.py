"""基于本地 Ollama (bge-m3 + qwen2.5:7b) 的双峰县个性化美食推荐引擎。

核心公式：
    综合分 = w_taste * 口味向量相似度 + w_value * 性价比分 + w_local * 本土烟火气分

注意：
- 仅使用人工/多源交叉核验后的 data/food_dataset.csv。
- 调用 qwen2.5:7b 生成解说时强制约束不得编造库外门店、地址或价格。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "food_dataset.csv"
CACHE_DIR = BASE_DIR / "outputs"
CACHE_META_PATH = CACHE_DIR / "embeddings_meta.json"
CACHE_VEC_PATH = CACHE_DIR / "embeddings_cache.npy"

OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen2.5:7b")


def load_dataset(path: Path = DATA_PATH) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"id": str})
    df["avg_price_cny"] = pd.to_numeric(df["avg_price_cny"], errors="coerce").fillna(30.0)
    df["is_chain_or_viral_bool"] = df["is_chain_or_viral"].astype(str).str.strip().isin(["是", "true", "True", "1"])
    return df


def build_item_text(row: pd.Series) -> str:
    """拼接用于 bge-m3 向量嵌入的富语义文本。"""
    return (
        f"名称：{row['name']}；"
        f"类型：{row['point_type']}；"
        f"品类：{row['category']}；"
        f"招牌菜/特产：{str(row['signature_dishes']).replace(';', '、')}；"
        f"口味标签：{str(row['taste_tags']).replace(';', '、')}；"
        f"口味特点：{row['taste_description']}；"
        f"本地风土背景：{row['local_heritage_note']}；"
        f"定位：{row['local_score_tag']}；"
        f"区域：{row['district']}"
    )


def ollama_embed(texts: list[str], model: str = EMBED_MODEL, timeout: int = 120) -> np.ndarray:
    resp = requests.post(
        f"{OLLAMA_URL}/api/embed",
        json={"model": model, "input": texts},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    vecs = np.asarray(data["embeddings"], dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vecs / norms


def get_dataset_embeddings(df: pd.DataFrame, model: str = EMBED_MODEL) -> np.ndarray:
    """带哈希校验的本地向量缓存，避免每次查询都重算。"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    texts = [build_item_text(row) for _, row in df.iterrows()]
    digest = hashlib.sha256(("|".join(texts) + f"|{model}").encode("utf-8")).hexdigest()

    if CACHE_VEC_PATH.exists() and CACHE_META_PATH.exists():
        meta = json.loads(CACHE_META_PATH.read_text(encoding="utf-8"))
        if meta.get("digest") == digest:
            return np.load(CACHE_VEC_PATH)

    vecs = ollama_embed(texts, model=model)
    np.save(CACHE_VEC_PATH, vecs)
    CACHE_META_PATH.write_text(
        json.dumps({"digest": digest, "model": model, "count": len(texts), "dim": int(vecs.shape[1])}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return vecs


def compute_value_score(price: float, max_budget: float, category: str) -> float:
    """性价比打分：预算内越实惠分越高，超预算平滑惩罚。"""
    price = max(float(price), 1.0)
    budget = max(float(max_budget), 10.0)
    # 粉面/特产/小吃价格本身较低，正餐价格相对较高，统一按预算比率评估
    if price <= budget:
        ratio = price / budget
        # 在预算内 0.15~1.0 之间映射到 1.0~0.68
        score = 1.0 - 0.32 * ratio
    else:
        over = (price - budget) / budget
        score = max(0.05, 0.68 * np.exp(-2.2 * over))
    if category == "粉面" and price <= 15:
        score = min(1.0, score + 0.05)
    return float(score)


def compute_local_heritage_score(row: pd.Series) -> float:
    """本土烟火气分：鼓励本地老店、传统产区与家常乡宴，抑制游客网红化。"""
    tag = str(row["local_score_tag"]).strip()
    base_map = {
        "本地老店": 0.92,
        "传统特产": 0.95,
        "社区日常": 0.85,
        "网红热门": 0.30,
        "待确认": 0.50,
    }
    score = base_map.get(tag, 0.60)
    if row["point_type"] == "home_banquet":
        score = min(1.0, score + 0.05)
    if bool(row["is_chain_or_viral_bool"]):
        # 景区周边游客属性适度降权，避免流水线式网红推荐
        score = max(0.15, score - 0.25)
    return float(score)


def recommend(
    query: str,
    max_budget: float = 60.0,
    top_k: int = 5,
    w_taste: float = 0.50,
    w_value: float = 0.30,
    w_local: float = 0.20,
    exclude_viral: bool = False,
    include_heritage_zones: bool = True,
    include_home_banquet: bool = True,
    df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """执行向量检索与三维度融合打分，返回 Top-K 推荐结果。"""
    if df is None:
        df = load_dataset()
    work_df = df.copy().reset_index(drop=True)
    all_vecs = get_dataset_embeddings(df)

    mask = np.ones(len(work_df), dtype=bool)
    if exclude_viral:
        mask &= ~work_df["is_chain_or_viral_bool"].to_numpy()
    if not include_heritage_zones:
        mask &= (work_df["point_type"] != "heritage_zone").to_numpy()
    if not include_home_banquet:
        mask &= (work_df["point_type"] != "home_banquet").to_numpy()

    work_df = work_df[mask].reset_index(drop=True)
    cand_vecs = all_vecs[mask]
    if work_df.empty:
        return work_df

    q_vec = ollama_embed([query])[0]
    raw_sims = cand_vecs @ q_vec

    # 归一化便于与性价比、本土烟火气分融合，同时保留原始余弦分
    sim_min, sim_max = float(raw_sims.min()), float(raw_sims.max())
    if sim_max - sim_min > 1e-6:
        norm_sims = (raw_sims - sim_min) / (sim_max - sim_min)
        # 保留 0.25 底分避免排名靠后者显得完全不相关
        taste_scores = 0.25 + 0.75 * norm_sims
    else:
        taste_scores = np.full_like(raw_sims, 0.75)

    w_sum = max(w_taste + w_value + w_local, 1e-6)
    w_t, w_v, w_l = w_taste / w_sum, w_value / w_sum, w_local / w_sum

    value_scores = np.array(
        [compute_value_score(r["avg_price_cny"], max_budget, str(r["category"])) for _, r in work_df.iterrows()],
        dtype=np.float32,
    )
    local_scores = np.array(
        [compute_local_heritage_score(r) for _, r in work_df.iterrows()],
        dtype=np.float32,
    )
    total_scores = w_t * taste_scores + w_v * value_scores + w_l * local_scores

    work_df["raw_cosine_sim"] = np.round(raw_sims, 4)
    work_df["taste_score"] = np.round(taste_scores * 100, 1)
    work_df["value_score"] = np.round(value_scores * 100, 1)
    work_df["local_score"] = np.round(local_scores * 100, 1)
    work_df["total_score"] = np.round(total_scores * 100, 1)
    work_df["within_budget"] = work_df["avg_price_cny"] <= max_budget

    work_df = work_df.sort_values("total_score", ascending=False).head(top_k).reset_index(drop=True)
    return work_df


def generate_grounded_explanation(
    query: str,
    max_budget: float,
    recs: pd.DataFrame,
    model: str = LLM_MODEL,
    timeout: int = 180,
) -> str:
    """调用本地 qwen2.5:7b，仅基于核验后的推荐列表生成人文导览解说。"""
    facts = []
    for i, row in recs.iterrows():
        facts.append(
            {
                "rank": int(i) + 1,
                "name": row["name"],
                "point_type": row["point_type"],
                "signature_dishes": str(row["signature_dishes"]).replace(";", "、"),
                "address": row["address"],
                "avg_price_cny": float(row["avg_price_cny"]),
                "price_note": row["price_note"],
                "taste_tags": str(row["taste_tags"]).replace(";", "、"),
                "local_heritage_note": row["local_heritage_note"],
                "local_score_tag": row["local_score_tag"],
                "verify_status": row["verify_status"],
                "scores": {
                    "综合分": float(row["total_score"]),
                    "口味分": float(row["taste_score"]),
                    "性价比分": float(row["value_score"]),
                    "本土烟火气分": float(row["local_score"]),
                },
            }
        )

    system_prompt = (
        "你是湖南娄底双峰县的本土美食向导。请严格遵守以下防幻觉规则：\n"
        "1. 只能引用我提供的核验数据里的门店/产区名称、地址、价格、招牌菜与风土背景，严禁新增任何库外店名或虚构门牌号。\n"
        "2. 价格请直接引用参考区间，不要自行改写。\n"
        "3. 如果条目属于 home_banquet（家常与乡宴），务必提醒读者这类味道主要在家庭厨房或乡间喜宴里，不要盲目寻找网红店；如果条目属于 heritage_zone 且注明“非堂食/食材采买”，务必明确提醒读者是去买食材或特产带回家做，而非堂食餐馆。\n"
        "4. 语气平实、温暖、有湘中乡土烟火气，禁止使用“绝绝子”“天花板”“必打卡网红店”等流水线词。\n"
        "5. 最后用 2~3 句给出一条合理的双峰寻味先后顺序建议，并提醒实探前用高德地图核对营业时间。"
    )
    user_prompt = (
        f"用户口味偏好：{query}\n"
        f"用户人均预算上限：{max_budget:.0f} 元\n"
        f"已通过 bge-m3 + 性价比 + 本土烟火气公式筛选出的 Top-{len(facts)} 核验结果：\n"
        f"{json.dumps(facts, ensure_ascii=False, indent=2)}\n\n"
        "请按排名逐条写出推荐理由（每条 60~90 字，兼顾口味匹配、性价比与双峰风土背景），并附上简短的寻味顺序建议。"
    )

    resp = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.2, "num_ctx": 4096},
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()["message"]["content"].strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="双峰县个性化美食推荐（bge-m3 + qwen2.5:7b）")
    parser.add_argument("--query", default="喜欢香辣下饭、筋道米粉和有锅气的家常老味道，避开网红店", help="个人口味偏好描述")
    parser.add_argument("--budget", type=float, default=55.0, help="人均预算上限（元）")
    parser.add_argument("--top-k", type=int, default=5, help="返回条数")
    parser.add_argument("--skip-llm", action="store_true", help="仅运行向量嵌入与打分，不调用 LLM 生成解说")
    parser.add_argument("--save", action="store_true", help="保存结果到 outputs/recommendation_demo.*")
    args = parser.parse_args()

    recs = recommend(args.query, max_budget=args.budget, top_k=args.top_k)
    print(f"\n查询：{args.query} | 预算上限：{args.budget:.0f} 元\n")
    cols = ["id", "name", "avg_price_cny", "raw_cosine_sim", "taste_score", "value_score", "local_score", "total_score"]
    print(recs[cols].to_string(index=False))

    explanation = ""
    if not args.skip_llm:
        print("\n正在调用本地 qwen2.5:7b 生成带双峰风土人情的推荐理由...\n")
        explanation = generate_grounded_explanation(args.query, args.budget, recs)
        print(explanation)

    if args.save:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "query": args.query,
            "max_budget": args.budget,
            "embed_model": EMBED_MODEL,
            "llm_model": LLM_MODEL,
            "results": recs.to_dict(orient="records"),
            "explanation": explanation,
        }
        (CACHE_DIR / "recommendation_demo.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        md_lines = [
            f"# 双峰县个性化美食推荐示例",
            f"",
            f"- **口味偏好**：{args.query}",
            f"- **预算上限**：{args.budget:.0f} 元/人",
            f"- **模型组合**：向量嵌入 `{EMBED_MODEL}` + 推荐解说 `{LLM_MODEL}`（本地 Ollama）",
            f"",
            f"| 排名 | 名称 | 类型 | 人均参考(元) | 原始余弦相似度 | 口味分 | 性价比分 | 本土烟火气分 | 综合分 |",
            f"| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for idx, r in recs.iterrows():
            md_lines.append(
                f"| {idx+1} | {r['name']} | {r['local_score_tag']} | {r['avg_price_cny']:.0f} | "
                f"{r['raw_cosine_sim']:.4f} | {r['taste_score']:.1f} | {r['value_score']:.1f} | "
                f"{r['local_score']:.1f} | **{r['total_score']:.1f}** |"
            )
        if explanation:
            md_lines.extend(["", "## 本地大模型人文推荐解说", "", explanation])
        (CACHE_DIR / "recommendation_demo.md").write_text("\n".join(md_lines), encoding="utf-8")
        print(f"\n已保存至 {CACHE_DIR / 'recommendation_demo.md'}")


if __name__ == "__main__":
    main()
