from __future__ import annotations

import json
from typing import Any, Dict, List
from openai import OpenAI

ALLOWED_MARKET_DIRECTIONS = ["偏多", "偏空", "震盪", "觀望"]
ALLOWED_IMPORTANCE = ["高", "中", "低"]
ALLOWED_MARKETS = ["台股", "美股", "中國/港股", "日本", "歐洲", "全球", "債券", "外匯", "商品", "加密貨幣"]
ALLOWED_INDUSTRIES = ["AI", "半導體", "電子/硬體", "金融", "能源", "原物料", "消費", "房地產", "生技", "航運", "政策/央行", "地緣政治"]
ALLOWED_CUSTOM_TAGS = [
    "重要新聞", "AI", "半導體", "台股", "美股", "總經", "央行/Fed", "財報",
    "匯率", "債券", "能源", "地緣政治", "待追蹤", "可寫報告", "考試連結"
]

def _filter_allowed(values: Any, allowed: List[str]) -> List[str]:
    if not isinstance(values, list):
        return []
    return [v for v in values if v in allowed]

def _fallback_payload(today: str, reason: str, market_text: str = "", news_text: str = "") -> Dict[str, Any]:
    """AI 摘要失敗時仍保留原始數據與新聞標題，讓這一天的紀錄不會是空的。"""
    return {
        "紀錄標題": f"{today} 每日經濟紀錄",
        "日期": today,
        "類型": "每日紀錄",
        "市場方向": "觀望",
        "重要程度": "中",
        "主要市場": ["台股", "美股", "全球", "債券", "外匯"],
        "產業主題": ["AI", "半導體", "政策/央行"],
        "自訂標籤": ["待追蹤", "總經"],
        "股市摘要": f"自動摘要失敗，需人工檢查。原因：{reason}",
        "總經摘要": "請人工補充利率、匯率、通膨、央行與債券市場資訊。",
        "新聞重點": news_text[:1900] or "請人工補充 5–8 則重要新聞。",
        "新動向/趨勢": "請人工補充產業與市場趨勢。",
        "關鍵數據": market_text[:1900] or "請人工檢查 yfinance 數據。",
        "影響分析": "請人工補充市場邏輯。",
        "觀察清單": "請人工補充明日與下週觀察重點。",
        "可能風險": "資料來源或模型摘要失敗。",
        "個人想法": "這筆資料需要人工檢查。",
        "資料來源": "yfinance, RSS feeds",
        "Codex狀態": "需人工檢查",
    }

def _pct(snapshot: Dict[str, Dict[str, Any]], name: str):
    item = (snapshot or {}).get(name) or {}
    return item.get("change_pct")

def _fmt_line(snapshot: Dict[str, Dict[str, Any]], name: str) -> str:
    item = (snapshot or {}).get(name) or {}
    if item.get("close") is None:
        return f"{name}：無資料"
    pct = item.get("change_pct")
    pct_text = f"{pct:+.2f}%" if isinstance(pct, (int, float)) else "—"
    return f"{name}：{item['close']:,}（{pct_text}）"

def rule_based_payload(
    today: str,
    snapshot: Dict[str, Dict[str, Any]],
    news_items: List[Dict[str, str]],
    reason: str = "",
) -> Dict[str, Any]:
    """不需要 AI 的版本：直接用數據與新聞標題產生紀錄，判斷欄位留給自己補。"""
    tw, us = _pct(snapshot, "台股加權指數"), _pct(snapshot, "S&P 500")
    moves = [x for x in (tw, us) if isinstance(x, (int, float))]
    if moves and all(x >= 0.5 for x in moves):
        direction = "偏多"
    elif moves and all(x <= -0.5 for x in moves):
        direction = "偏空"
    elif moves:
        direction = "震盪"
    else:
        direction = "觀望"

    equities = ["台股加權指數", "櫃買指數", "S&P 500", "Nasdaq", "Dow Jones", "費半", "台積電", "NVIDIA"]
    macro = ["US 10Y Yield", "DXY", "VIX", "WTI Oil", "Gold", "USD/TWD"]
    vix = (snapshot or {}).get("VIX", {}).get("close")
    risks = "VIX 高於 25，市場波動偏高。" if isinstance(vix, (int, float)) and vix > 25 else "請自行補充。"

    headlines = [
        f"{i}. {n.get('title', '')}（{n.get('source', '')}）"
        for i, n in enumerate(news_items[:8], start=1)
    ]
    note = "本日為自動數據紀錄（未使用 AI 摘要）。"
    if reason:
        note += f" AI 摘要未執行：{reason[:150]}"

    return {
        "紀錄標題": f"{today} 每日經濟紀錄",
        "日期": today,
        "類型": "每日紀錄",
        "市場方向": direction,
        "重要程度": "中",
        "主要市場": ["台股", "美股", "全球", "債券", "外匯", "商品"],
        "產業主題": ["半導體", "政策/央行"],
        "自訂標籤": ["待追蹤", "台股", "美股", "總經"],
        "股市摘要": "\n".join(_fmt_line(snapshot, n) for n in equities),
        "總經摘要": "\n".join(_fmt_line(snapshot, n) for n in macro),
        "新聞重點": "\n".join(headlines) or "今日未抓到新聞。",
        "新動向/趨勢": "請自行補充。",
        "關鍵數據": "\n".join(_fmt_line(snapshot, n) for n in (snapshot or {}).keys())[:1900],
        "影響分析": "請自行補充。",
        "觀察清單": "請自行補充。",
        "可能風險": risks,
        "個人想法": "（自己補上今天的觀察）",
        "資料來源": "yfinance, RSS feeds",
        "Codex狀態": "待整理",
    }

def summarize_daily_report(
    *,
    client: OpenAI | None,
    model: str,
    today: str,
    market_text: str,
    news_text: str,
    market_snapshot: Dict[str, Dict[str, Any]] | None = None,
    news_items: List[Dict[str, str]] | None = None,
) -> Dict[str, Any]:
    if client is None:
        return rule_based_payload(today, market_snapshot or {}, news_items or [], "未設定 OPENAI_API_KEY")
    system = (
        "你是財金系學生的市場研究助理。"
        "你要根據市場數據與新聞，產生可寫入 Notion 的繁體中文每日經濟紀錄。"
        "請避免空泛評論，每一段要有「數據或事件 → 市場反應 → 可能影響」邏輯。"
        "輸出必須是純 JSON，不要 markdown，不要解釋。"
    )

    user = f"""
今天日期：{today}

市場數據：
{market_text}

新聞資料：
{news_text}

請輸出 JSON，欄位必須完全如下：
{{
  "紀錄標題": "{today} 每日經濟紀錄",
  "日期": "{today}",
  "類型": "每日紀錄",
  "市場方向": "偏多/偏空/震盪/觀望",
  "重要程度": "高/中/低",
  "主要市場": ["台股", "美股", "全球", "債券", "外匯", "商品"],
  "產業主題": ["AI", "半導體", "政策/央行"],
  "自訂標籤": ["重要新聞", "AI", "半導體", "台股", "美股", "總經", "央行/Fed", "待追蹤"],
  "股市摘要": "...",
  "總經摘要": "...",
  "新聞重點": "...",
  "新動向/趨勢": "...",
  "關鍵數據": "...",
  "影響分析": "...",
  "觀察清單": "...",
  "可能風險": "...",
  "個人想法": "...",
  "資料來源": "...",
  "Codex狀態": "已由 Codex 寫入"
}}

限制：
1. 市場方向只能是：偏多、偏空、震盪、觀望。
2. 重要程度只能是：高、中、低。
3. 主要市場只能從這些選：{ALLOWED_MARKETS}
4. 產業主題只能從這些選：{ALLOWED_INDUSTRIES}
5. 自訂標籤只能從這些選：{ALLOWED_CUSTOM_TAGS}
6. 新聞重點請列 5–8 則，每則包含：事件、原因、影響。
7. 個人想法請用財金系學生口吻，連結一個課堂概念，例如利率、匯率、通膨、景氣循環、公司財報或資金流。
"""

    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        content = resp.choices[0].message.content or "{}"
        payload = json.loads(content)

        payload["紀錄標題"] = str(payload.get("紀錄標題") or f"{today} 每日經濟紀錄")
        payload["日期"] = today
        payload["類型"] = "每日紀錄"
        if payload.get("市場方向") not in ALLOWED_MARKET_DIRECTIONS:
            payload["市場方向"] = "觀望"
        if payload.get("重要程度") not in ALLOWED_IMPORTANCE:
            payload["重要程度"] = "中"

        payload["主要市場"] = _filter_allowed(payload.get("主要市場"), ALLOWED_MARKETS)
        payload["產業主題"] = _filter_allowed(payload.get("產業主題"), ALLOWED_INDUSTRIES)
        payload["自訂標籤"] = _filter_allowed(payload.get("自訂標籤"), ALLOWED_CUSTOM_TAGS)

        if not payload["主要市場"]:
            payload["主要市場"] = ["台股", "美股", "全球"]
        if not payload["產業主題"]:
            payload["產業主題"] = ["政策/央行"]
        if not payload["自訂標籤"]:
            payload["自訂標籤"] = ["待追蹤"]

        payload["Codex狀態"] = "已由 Codex 寫入"
        return payload
    except Exception as exc:
        if market_snapshot is not None:
            return rule_based_payload(today, market_snapshot, news_items or [], str(exc))
        return _fallback_payload(today, str(exc)[:300], market_text, news_text)
