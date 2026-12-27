"""拓展加分：双峰家乡美食地图 Streamlit 交互式演示界面。

启动方式：
    streamlit run src/app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from build_map import OUT_HTML, build_map
from recommend import EMBED_MODEL, LLM_MODEL, generate_grounded_explanation, load_dataset, recommend

BASE_DIR = Path(__file__).resolve().parent.parent
IMG_DIR = BASE_DIR / "douyin_materials" / "images"
CATALOG_PATH = BASE_DIR / "data" / "food_catalog_13.csv"

st.set_page_config(page_title="双峰家乡美食地图（本地开源大模型）", page_icon="🌶️", layout="wide")

st.title("🌶️ 湖南娄底·双峰家乡美食地图")
st.caption(f"本地开源模型驱动：向量嵌入 `{EMBED_MODEL}` + 生成解说 `{LLM_MODEL}` ｜ 核验数据优先，拒绝网红流水推荐")

with st.sidebar:
    st.header("个人口味偏好设置")
    preset = st.selectbox(
        "快捷口味场景",
        [
            "自定义",
            "香辣下饭、锅气十足的本地家常菜",
            "清晨嗦一碗筋道红汤米粉，经济实惠",
            "带双峰非遗特产伴手礼回家送亲友",
            "了解双峰传统喜宴和家里老味道",
        ],
    )
    default_q = (
        "喜欢香辣咸香、本地烟火气老店，最好能吃到米粉或下饭土菜"
        if preset == "自定义"
        else preset
    )
    query = st.text_area("输入你的口味偏好", value=default_q, height=90)
    max_budget = st.slider("人均预算上限（元）", min_value=10, max_value=120, value=55, step=5)
    top_k = st.slider("推荐结果数量 Top-K", min_value=3, max_value=8, value=5)

    st.subheader("打分权重配置")
    w_taste = st.slider("口味向量匹配权重", 0.0, 1.0, 0.50, 0.05)
    w_value = st.slider("性价比权重", 0.0, 1.0, 0.30, 0.05)
    w_local = st.slider("本土烟火气权重", 0.0, 1.0, 0.20, 0.05)

    st.subheader("筛选条件")
    exclude_viral = st.checkbox("过滤含景区/游客属性点位", value=False)
    include_heritage = st.checkbox("包含地理标志/特产产区", value=True)
    include_home = st.checkbox("包含家常与乡宴非标风味", value=True)
    use_llm = st.checkbox("同时调用 qwen2.5:7b 生成人文推荐词", value=True)

tab1, tab2, tab3 = st.tabs(["🎯 个性化推荐", "🗺️ 交互式美食地图", "🍲 13 道双峰风味图鉴"])

df = load_dataset()

with tab1:
    if st.button("开始匹配推荐", type="primary"):
        with st.spinner("正在调用本地 bge-m3 向量检索与融合打分..."):
            recs = recommend(
                query=query,
                max_budget=float(max_budget),
                top_k=top_k,
                w_taste=w_taste,
                w_value=w_value,
                w_local=w_local,
                exclude_viral=exclude_viral,
                include_heritage_zones=include_heritage,
                include_home_banquet=include_home,
                df=df,
            )
        if recs.empty:
            st.warning("当前筛选条件下没有匹配条目，请放宽筛选选项。")
        else:
            st.subheader(f"Top-{len(recs)} 推荐结果")
            for idx, r in recs.iterrows():
                with st.container(border=True):
                    c1, c2 = st.columns([3, 1.4])
                    with c1:
                        budget_flag = "✅ 预算内" if r["within_budget"] else "⚠️ 超出预算"
                        st.markdown(f"**#{idx+1} {r['name']}**  `{r['local_score_tag']}`  {budget_flag}")
                        st.write(f"招牌：{str(r['signature_dishes']).replace(';', '、')} ｜ 参考人均：**¥{r['avg_price_cny']:.0f}**（{r['price_note']}）")
                        st.write(f"地址：{r['address']}")
                        st.caption(f"风土背景：{r['local_heritage_note']}")
                    with c2:
                        st.metric("综合得分", f"{r['total_score']} / 100")
                        st.progress(min(1.0, float(r["taste_score"]) / 100.0), text=f"口味 {r['taste_score']}")
                        st.progress(min(1.0, float(r["value_score"]) / 100.0), text=f"性价比 {r['value_score']}")
                        st.progress(min(1.0, float(r["local_score"]) / 100.0), text=f"烟火气 {r['local_score']}")

            if use_llm:
                with st.spinner("正在调用本地 qwen2.5:7b 生成带双峰风土的推荐解说..."):
                    explanation = generate_grounded_explanation(query, float(max_budget), recs)
                st.subheader("本地大模型风土推荐解说")
                st.markdown(explanation)
    else:
        st.info("在左侧调整你的口味偏好与预算，点击「开始匹配推荐」即可体验本地向量检索推荐。")

with tab2:
    if not OUT_HTML.exists():
        build_map(df, OUT_HTML)
    st.subheader("双峰县交互式美食地图与两条寻味路线")
    components.html(OUT_HTML.read_text(encoding="utf-8"), height=660, scrolling=False)

with tab3:
    catalog = pd.read_csv(CATALOG_PATH, dtype={"id": str})
    cols = st.columns(3)
    for i, r in catalog.iterrows():
        with cols[i % 3]:
            with st.container(border=True):
                img_file = str(r.get("image_file", ""))
                img_path = IMG_DIR / img_file
                if img_file and not img_file.startswith("（") and img_path.exists():
                    st.image(str(img_path), use_container_width=True)
                else:
                    st.caption("（暂无实拍原图）")
                st.markdown(f"**{r['dish_name']}** `{r['category']}`")
                st.write(str(r["taste_description"]))
                st.caption(f"风土背景：{r['local_heritage_note']}")
