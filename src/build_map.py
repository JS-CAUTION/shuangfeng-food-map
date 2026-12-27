"""生成双峰县交互式可视化美食地图（含图文卡片、风土故事与两条寻味路线）。

导出文件：outputs/shuangfeng_food_map.html（单文件离线可用，内嵌压缩后的菜品图）
"""

from __future__ import annotations

import base64
import html
import io
import math
from pathlib import Path

import folium
import pandas as pd
from folium.plugins import MarkerCluster, MeasureControl
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "food_dataset.csv"
CATALOG_PATH = BASE_DIR / "data" / "food_catalog_13.csv"
IMG_DIR = BASE_DIR / "douyin_materials" / "images"
OUT_HTML = BASE_DIR / "outputs" / "shuangfeng_food_map.html"

TYPE_STYLE = {
    "entity_store": {"label": "实体餐馆 / 老店", "color": "red", "hex": "#d9534f", "icon": "cutlery"},
    "heritage_zone": {"label": "地理标志 / 传统特产产区", "color": "green", "hex": "#2f855a", "icon": "leaf"},
    "home_banquet": {"label": "家常与乡宴非标风味", "color": "purple", "hex": "#6b46c1", "icon": "home"},
}


def _out_of_china(lat: float, lon: float) -> bool:
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(x: float, y: float) -> float:
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x: float, y: float) -> float:
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def wgs84_to_gcj02(lat: float, lon: float) -> tuple[float, float]:
    """将 WGS-84 坐标转换为高德地图使用的 GCJ-02 坐标，避免国内底图出现约 300~500 米偏移。"""
    if _out_of_china(lat, lon):
        return lat, lon
    a = 6378245.0
    ee = 0.00669342162296594323
    d_lat = _transform_lat(lon - 105.0, lat - 35.0)
    d_lon = _transform_lon(lon - 105.0, lat - 35.0)
    rad_lat = lat / 180.0 * math.pi
    magic = math.sin(rad_lat)
    magic = 1 - ee * magic * magic
    sqrt_magic = math.sqrt(magic)
    d_lat = (d_lat * 180.0) / ((a * (1 - ee)) / (magic * sqrt_magic) * math.pi)
    d_lon = (d_lon * 180.0) / (a / sqrt_magic * math.cos(rad_lat) * math.pi)
    return lat + d_lat, lon + d_lon


def img_to_base64_thumb(filename: str, max_width: int = 280) -> str:
    """将菜品图裁剪上半部分实拍区并压成 JPEG data URI，避免 HTML 过大。"""
    if not filename or filename.startswith("（"):
        return ""
    path = IMG_DIR / filename
    if not path.exists():
        return ""
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            w, h = im.size
            # 抖音图文卡片上半部分通常是菜品实拍图，保留完整比例稍作裁边更美观
            crop_box = (int(w * 0.09), 0, int(w * 0.91), int(h * 0.56))
            if crop_box[2] > crop_box[0] and crop_box[3] > crop_box[1]:
                im = im.crop(crop_box)
            ratio = max_width / float(im.width)
            new_size = (max_width, max(1, int(im.height * ratio)))
            im = im.resize(new_size, Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=76, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return ""


def build_popup_html(row: pd.Series, thumb_uri: str) -> str:
    style = TYPE_STYLE.get(row["point_type"], TYPE_STYLE["entity_store"])
    dishes = "、".join(str(row["signature_dishes"]).split(";"))
    tags = "".join(
        f'<span style="display:inline-block;background:#f7efe1;color:#8c4a1c;'
        f'border-radius:10px;padding:1px 7px;margin:2px 3px 2px 0;font-size:11px;">{html.escape(t)}</span>'
        for t in str(row["taste_tags"]).split(";") if t.strip()
    )
    img_block = (
        f'<img src="{thumb_uri}" style="width:100%;max-height:145px;object-fit:cover;'
        f'border-radius:8px;margin-bottom:8px;border:1px solid #eadcc8;" />'
        if thumb_uri else ""
    )
    viral_badge = (
        '<span style="background:#fff3cd;color:#856404;font-size:11px;padding:1px 6px;border-radius:4px;margin-left:4px;">含景区游客属性</span>'
        if str(row["is_chain_or_viral"]).strip() == "是" else ""
    )
    non_dine_badge = (
        '<span style="background:#e6f2ff;color:#1d4ed8;font-size:11px;padding:1px 6px;border-radius:4px;margin-left:4px;">食材采买·非堂食</span>'
        if "非堂食" in str(row.get("price_note", "")) or "非堂食" in str(row.get("verify_status", "")) else ""
    )
    return f"""
    <div style="width:285px;font-family:'Microsoft YaHei','PingFang SC',sans-serif;line-height:1.45;color:#2d241e;">
      {img_block}
      <div style="font-size:15px;font-weight:700;margin-bottom:3px;color:#1f1611;">{html.escape(str(row['name']))}</div>
      <div style="margin-bottom:6px;">
        <span style="background:{style['hex']};color:#fff;font-size:11px;padding:1px 7px;border-radius:4px;">{html.escape(style['label'])}</span>
        <span style="background:#edf2f7;color:#2d3748;font-size:11px;padding:1px 6px;border-radius:4px;margin-left:4px;">{html.escape(str(row['local_score_tag']))}</span>
        {viral_badge}{non_dine_badge}
      </div>
      <div style="font-size:12px;margin-bottom:4px;"><b>招牌风味：</b>{html.escape(dishes)}</div>
      <div style="font-size:12px;margin-bottom:4px;"><b>参考人均：</b><span style="color:#c05621;font-weight:700;">约 ¥{float(row['avg_price_cny']):.0f}</span>（{html.escape(str(row['price_note']))}）</div>
      <div style="font-size:12px;margin-bottom:4px;"><b>位置信息：</b>{html.escape(str(row['address']))}</div>
      <div style="margin:5px 0;">{tags}</div>
      <div style="font-size:12px;background:#fcf8f1;border-left:3px solid #d69e2e;padding:5px 8px;border-radius:0 6px 6px 0;margin-top:5px;">
        <b>风土背景：</b>{html.escape(str(row['local_heritage_note']))}
      </div>
      <div style="font-size:11px;color:#718096;margin-top:6px;">
        核验状态：<b>{html.escape(str(row['verify_status']))}</b> · {html.escape(str(row['verify_date']))}
      </div>
    </div>
    """


def build_gallery_overlay_html(
    catalog: pd.DataFrame,
    map_var: str,
    county_center: tuple[float, float],
    town_center: tuple[float, float],
    home_center: tuple[float, float],
) -> str:
    """在地图四周增加标题栏、快捷视角切换、不遮挡比例尺的图例与可折叠“双峰13道风味图鉴”。"""
    cards = []
    for _, r in catalog.iterrows():
        thumb = img_to_base64_thumb(str(r.get("image_file", "")), max_width=160)
        img_html = (
            f'<img src="{thumb}" style="width:68px;height:52px;object-fit:cover;border-radius:6px;flex-shrink:0;" />'
            if thumb else
            '<div style="width:68px;height:52px;border-radius:6px;background:#efe4d2;color:#8c4a1c;'
            'display:flex;align-items:center;justify-content:center;font-size:10.5px;text-align:center;'
            'line-height:1.2;flex-shrink:0;">暂无<br/>实拍图</div>'
        )
        cards.append(
            f'<div style="display:flex;gap:8px;padding:7px;border-bottom:1px solid #f0e6d6;align-items:flex-start;">'
            f'{img_html}'
            f'<div style="font-size:11.5px;line-height:1.35;">'
            f'<div style="font-weight:700;color:#2b1e14;">{html.escape(str(r["dish_name"]))} '
            f'<span style="font-weight:400;color:#a06b2e;">[{html.escape(str(r["category"]))}]</span></div>'
            f'<div style="color:#5c4a3a;margin-top:2px;">{html.escape(str(r["taste_description"]))}</div>'
            f'</div></div>'
        )
    cards_html = "".join(cards)
    return f"""
    <div id="sf-header" style="position:fixed;top:12px;left:56px;z-index:999;background:rgba(255,252,246,0.96);
      border:1px solid #dfd0b8;border-radius:10px;padding:10px 14px;box-shadow:0 4px 16px rgba(45,30,15,0.14);
      font-family:'Microsoft YaHei','PingFang SC',sans-serif;max-width:445px;">
      <div style="font-size:15px;font-weight:700;color:#4a2b13;">湖南娄底·双峰家乡美食地图（起点：杏子铺镇）</div>
      <div style="font-size:11.5px;color:#745c44;margin-top:3px;line-height:1.45;">
        开源模型 bge-m3 + qwen2.5:7b 驱动 · 高德中文底图（已转 GCJ-02）<br/>
        <span style="color:#b7791f;">注：仅标镇级/街区公共坐标，不含私人住址；导航请以高德地图为准</span>
      </div>
      <div style="margin-top:7px;display:flex;gap:6px;flex-wrap:wrap;">
        <button onclick="{map_var}.setView([{home_center[0]:.5f},{home_center[1]:.5f}], 13);"
          style="background:#d69e2e;color:#fff;border:none;border-radius:6px;padding:4px 9px;font-size:11.5px;cursor:pointer;font-weight:600;">
          ★ 杏子铺镇（家乡起点）
        </button>
        <button onclick="{map_var}.setView([{town_center[0]:.5f},{town_center[1]:.5f}], 14);"
          style="background:#dd6b20;color:#fff;border:none;border-radius:6px;padding:4px 9px;font-size:11.5px;cursor:pointer;font-weight:600;">
          放大到永丰县城（路线A）
        </button>
        <button onclick="{map_var}.setView([{county_center[0]:.5f},{county_center[1]:.5f}], 10);"
          style="background:#2b6cb0;color:#fff;border:none;border-radius:6px;padding:4px 9px;font-size:11.5px;cursor:pointer;font-weight:600;">
          返回双峰全景（路线B）
        </button>
      </div>
    </div>

    <div id="sf-legend" style="position:fixed;bottom:68px;left:14px;z-index:999;background:rgba(255,252,246,0.96);
      border:1px solid #dfd0b8;border-radius:10px;padding:9px 12px;box-shadow:0 4px 12px rgba(45,30,15,0.14);
      font-family:'Microsoft YaHei','PingFang SC',sans-serif;font-size:12px;color:#3b2a1e;">
      <div style="font-weight:700;margin-bottom:4px;">图例与路线说明</div>
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#d69e2e;margin-right:6px;"></span>★ 杏子铺镇（家乡原点）</div>
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#d9534f;margin-right:6px;"></span>实体餐馆 / 米粉老店</div>
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#2f855a;margin-right:6px;"></span>地理标志 / 传统特产产区</div>
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#6b46c1;margin-right:6px;"></span>家常与乡宴非标风味</div>
      <div style="margin-top:4px;border-top:1px dashed #d8c8b0;padding-top:4px;">
        <div><span style="display:inline-block;width:16px;height:3px;background:#dd6b20;vertical-align:middle;margin-right:6px;"></span>路线A：永丰县城一日烟火线</div>
        <div><span style="display:inline-block;width:16px;height:3px;border-top:3px dashed #2b6cb0;vertical-align:middle;margin-right:6px;"></span>路线B：杏子铺出发·四镇寻味线</div>
      </div>
    </div>

    <div style="position:fixed;bottom:28px;right:14px;z-index:1000;font-family:'Microsoft YaHei','PingFang SC',sans-serif;">
      <button onclick="var p=document.getElementById('sf-catalog-panel');p.style.display=(p.style.display==='none'?'block':'none');"
        style="background:#8c4a1c;color:#fff;border:none;border-radius:20px;padding:8px 15px;font-size:12.5px;font-weight:700;
        cursor:pointer;box-shadow:0 4px 12px rgba(45,30,15,0.22);">
        展开/收起：双峰 13 道风味图鉴
      </button>
      <div id="sf-catalog-panel" style="display:none;position:absolute;right:0;bottom:44px;width:335px;max-height:420px;
        overflow-y:auto;background:rgba(255,252,246,0.98);border:1px solid #dfd0b8;border-radius:12px;
        box-shadow:0 8px 24px rgba(45,30,15,0.2);">
        <div style="position:sticky;top:0;background:#f7efe1;padding:8px 12px;font-size:13px;font-weight:700;
          color:#4a2b13;border-bottom:1px solid #e2d1b6;">双峰 13 道地方风味图鉴（来自图文核验）</div>
        {cards_html}
      </div>
    </div>
    """


def build_map(df: pd.DataFrame | None = None, out_path: Path = OUT_HTML) -> Path:
    if df is None:
        df = pd.read_csv(DATA_PATH, dtype={"id": str})
    catalog = pd.read_csv(CATALOG_PATH, dtype={"id": str})

    county_center = wgs84_to_gcj02(27.470, 112.215)
    town_center = wgs84_to_gcj02(27.456, 112.196)
    home_center = wgs84_to_gcj02(27.6200, 112.2342)

    # 不加载默认 OSM，显式把高德全中文底图设为唯一默认开启底图
    m = folium.Map(
        location=list(county_center),
        zoom_start=10,
        tiles=None,
        control_scale=True,
    )
    # 注意：Folium 的 LayerControl 会把最后一个加入的 base layer 设为默认选中，
    # 因此把「高德中文地图（默认）」放在最后添加，并移除会拦 file:// 的 OpenStreetMap 备用层
    folium.TileLayer(
        tiles="https://webst02.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
        attr="&copy; 高德卫星影像",
        name="高德卫星影像",
        show=False,
    ).add_to(m)
    folium.TileLayer(
        tiles="https://webrd02.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
        attr="&copy; 高德地图 AutoNavi（免 Key 中文底图）",
        name="高德中文地图（默认）",
        show=True,
    ).add_to(m)

    # 按类型分组图层，便于开关筛选
    groups = {
        k: folium.FeatureGroup(name=v["label"], show=True).add_to(m)
        for k, v in TYPE_STYLE.items()
    }
    id_to_coord: dict[str, tuple[float, float]] = {}

    for _, row in df.iterrows():
        lat, lon = wgs84_to_gcj02(float(row["latitude"]), float(row["longitude"]))
        id_to_coord[str(row["id"])] = (lat, lon)
        style = TYPE_STYLE.get(str(row["point_type"]), TYPE_STYLE["entity_store"])
        thumb = img_to_base64_thumb(str(row.get("image_file", "")))
        popup_html = build_popup_html(row, thumb)
        tooltip = f"{row['name']} | 约¥{float(row['avg_price_cny']):.0f} | {row['local_score_tag']}"

        if str(row["id"]) == "SF13":
            icon = folium.Icon(color="orange", icon="star", prefix="fa")
        else:
            icon = folium.Icon(color=style["color"], icon=style["icon"], prefix="fa")

        folium.Marker(
            location=[lat, lon],
            tooltip=tooltip,
            popup=folium.Popup(popup_html, max_width=310),
            icon=icon,
        ).add_to(groups[str(row["point_type"])])

    # 路线 A：永丰县城一日烟火线（步行/短途打车）
    route_a_ids = ["SF01", "SF03", "SF08", "SF04", "SF05"]
    route_a_coords = [id_to_coord[i] for i in route_a_ids if i in id_to_coord]
    fg_a = folium.FeatureGroup(name="路线A：永丰县城一日烟火线", show=True).add_to(m)
    folium.PolyLine(
        route_a_coords,
        color="#dd6b20",
        weight=4,
        opacity=0.88,
        tooltip="路线A：早梁记嗦粉 → 午强胖家常菜 → 下午永丰老街辣酱乔饼 → 晚体验合菜扣肉",
    ).add_to(fg_a)

    # 路线 B：从家乡杏子铺镇出发的寻味环线（顺时针不交叉）
    route_b_ids = ["SF13", "SF10", "SF09", "SF11", "SF06", "SF08"]
    route_b_coords = [id_to_coord[i] for i in route_b_ids if i in id_to_coord]
    fg_b = folium.FeatureGroup(name="路线B：杏子铺出发·四镇寻味线", show=True).add_to(m)
    folium.PolyLine(
        route_b_coords,
        color="#2b6cb0",
        weight=3.5,
        opacity=0.82,
        dash_array="8, 7",
        tooltip="路线B：杏子铺镇(起点) → 香铺坳灿豆腐 → 青树坪镇米粉淮山 → 锁石镇豆豉 → 荷叶镇腊肉 → 永丰辣酱乔饼",
    ).add_to(fg_b)

    # 为乡镇产区节点添加半透明范围圆圈，提醒为产区片区而非单个门牌
    for zid in ["SF08", "SF09", "SF10", "SF11", "SF13"]:
        if zid in id_to_coord:
            folium.Circle(
                location=id_to_coord[zid],
                radius=1300,
                color="#d69e2e" if zid == "SF13" else "#2f855a",
                fill=True,
                fill_opacity=0.13 if zid == "SF13" else 0.10,
                weight=1.6,
            ).add_to(groups["heritage_zone"])

    if id_to_coord:
        lats = [c[0] for c in id_to_coord.values()]
        lons = [c[1] for c in id_to_coord.values()]
        m.fit_bounds([[min(lats) - 0.03, min(lons) - 0.05], [max(lats) + 0.04, max(lons) + 0.05]])

    MeasureControl(position="topleft", primary_length_unit="kilometers").add_to(m)
    folium.LayerControl(position="topright", collapsed=False).add_to(m)
    m.get_root().html.add_child(
        folium.Element(build_gallery_overlay_html(catalog, m.get_name(), county_center, town_center, home_center))
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(out_path))
    return out_path


if __name__ == "__main__":
    saved = build_map()
    size_kb = saved.stat().st_size / 1024
    print(f"已生成交互式双峰美食地图：{saved}（{size_kb:.1f} KB）")
