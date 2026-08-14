"""Market Dashboard — provider status, indices, watchlist and K-lines."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# 将 dashboard/ 加入 sys.path 以便 import _sidebar
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _sidebar import require_client

from qmt_bridge import MarketEngine
from qmt_bridge.market_engine import MarketOverview, MarketQuote, normalise_symbols


DEFAULT_WATCHLIST = "000001.SZ, 600519.SH, 000858.SZ"
OVERVIEW_KEY = "market_overview"
SOURCE_KEY = "market_overview_source"


def _metric_value(value: float | None) -> str:
    return "--" if value is None else f"{value:,.2f}"


def _metric_delta(value: float | None) -> str | None:
    return None if value is None else f"{value:+.2f}%"


def _status_text(overview: MarketOverview) -> str:
    return {
        "READY": "🟢 正常",
        "DEGRADED": "🟡 部分可用",
        "QUOTE_DISCONNECTED": "🔴 行情未连接",
        "BRIDGE_DOWN": "🔴 Bridge 异常",
    }.get(overview.status, overview.status)


def _quote_row(quote: MarketQuote) -> dict:
    return {
        "代码": quote.symbol,
        "名称": quote.name,
        "最新价": quote.last_price,
        "涨跌额": quote.change,
        "涨跌幅(%)": quote.change_pct,
        "开盘": quote.open_price,
        "最高": quote.high_price,
        "最低": quote.low_price,
        "买一": quote.bid1,
        "卖一": quote.ask1,
        "成交量": quote.volume,
        "成交额": quote.amount,
        "行情时间": quote.quote_time,
        "状态": quote.data_status,
    }


def _render_indices(quotes: tuple[MarketQuote, ...]) -> None:
    st.subheader("主要指数")
    if not quotes:
        st.info("暂无指数行情。")
        return

    visible = quotes[:6]
    columns = st.columns(min(3, len(visible)))
    for index, quote in enumerate(visible):
        label = quote.name or quote.symbol
        with columns[index % len(columns)]:
            st.metric(
                label,
                _metric_value(quote.last_price),
                delta=_metric_delta(quote.change_pct),
            )


def _render_watchlist(quotes: tuple[MarketQuote, ...]) -> None:
    st.subheader("自选股行情")
    if not quotes:
        st.info("自选列表为空。")
        return

    frame = pd.DataFrame([_quote_row(quote) for quote in quotes])
    st.dataframe(
        frame,
        width="stretch",
        hide_index=True,
        column_config={
            "最新价": st.column_config.NumberColumn(format="%.3f"),
            "涨跌额": st.column_config.NumberColumn(format="%+.3f"),
            "涨跌幅(%)": st.column_config.NumberColumn(format="%+.2f%%"),
            "开盘": st.column_config.NumberColumn(format="%.3f"),
            "最高": st.column_config.NumberColumn(format="%.3f"),
            "最低": st.column_config.NumberColumn(format="%.3f"),
            "买一": st.column_config.NumberColumn(format="%.3f"),
            "卖一": st.column_config.NumberColumn(format="%.3f"),
            "成交量": st.column_config.NumberColumn(format="%.0f"),
            "成交额": st.column_config.NumberColumn(format="%.0f"),
        },
    )


def _render_kline(engine: MarketEngine, symbols: list[str]) -> None:
    st.subheader("K 线")
    if not symbols:
        st.info("请先在上方添加至少一个股票代码。")
        return

    col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
    with col1:
        symbol = st.selectbox("股票代码", symbols, key="kline_stock")
    with col2:
        periods = list(getattr(engine.client, "supported_periods", ())) or [
            "1d",
            "1m",
            "5m",
            "15m",
            "30m",
            "60m",
        ]
        period = st.selectbox(
            "周期",
            periods,
            key="kline_period",
        )
    with col3:
        count = st.number_input(
            "条数",
            value=120,
            min_value=10,
            max_value=1000,
            step=10,
            key="kline_count",
        )
    with col4:
        dividend_type = st.selectbox(
            "复权",
            ["none", "front", "back"],
            format_func=lambda value: {
                "none": "不复权",
                "front": "前复权",
                "back": "后复权",
            }[value],
            key="kline_dividend",
        )

    if not st.button("加载 K 线", key="btn_kline"):
        st.caption("选择参数后点击“加载 K 线”。")
        return

    try:
        with st.spinner("正在获取 K 线..."):
            data = engine.get_history(
                symbol,
                period=period,
                count=int(count),
                dividend_type=dividend_type,
            )
        frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data or [])
        if frame.empty:
            st.info("未获取到 K 线数据，请确认股票代码、周期和网络连接。")
            return

        required = {"open", "high", "low", "close"}
        missing = required.difference(frame.columns)
        if missing:
            st.error(f"K 线数据缺少字段: {', '.join(sorted(missing))}")
            return

        x_axis = frame["time"] if "time" in frame.columns else frame.index
        price_figure = go.Figure(
            data=[
                go.Candlestick(
                    x=x_axis,
                    open=frame["open"],
                    high=frame["high"],
                    low=frame["low"],
                    close=frame["close"],
                    name=symbol,
                )
            ]
        )
        price_figure.update_layout(
            title=f"{symbol} · {period}",
            xaxis_rangeslider_visible=False,
            height=500,
            margin=dict(l=20, r=20, t=50, b=20),
        )
        st.plotly_chart(price_figure, width="stretch")

        if "volume" in frame.columns:
            volume_figure = go.Figure(
                data=[go.Bar(x=x_axis, y=frame["volume"], marker_color="#4C78A8")]
            )
            volume_figure.update_layout(
                title="成交量",
                height=220,
                margin=dict(l=20, r=20, t=45, b=20),
            )
            st.plotly_chart(volume_figure, width="stretch")

        with st.expander("查看原始 K 线数据"):
            st.dataframe(frame, width="stretch")
    except Exception as exc:
        st.error(f"K 线获取失败: {exc}")


st.set_page_config(page_title="Market Dashboard - QMT Trading Skill", layout="wide")
st.title("Market Dashboard")
st.caption(
    "第一阶段 · Ubuntu 本机只读行情快照。实时 WebSocket 与自动刷新将在下一阶段接入。"
)

client = require_client()
engine = MarketEngine(client)

control_left, control_right = st.columns([5, 1])
with control_left:
    watchlist_text = st.text_input(
        "自选股（代码用逗号分隔）",
        value=DEFAULT_WATCHLIST,
        key="market_watchlist",
    )
with control_right:
    st.write("")
    st.write("")
    refresh_clicked = st.button("刷新行情", type="primary", width="stretch")

symbols = normalise_symbols(watchlist_text.split(","))
source = getattr(client, "base_url", "")
provider_name = getattr(client, "provider_name", "QMT Bridge")
should_refresh = (
    refresh_clicked
    or OVERVIEW_KEY not in st.session_state
    or st.session_state.get(SOURCE_KEY) != source
)

if should_refresh:
    with st.spinner(f"正在从{provider_name}获取行情..."):
        st.session_state[OVERVIEW_KEY] = engine.refresh(symbols)
        st.session_state[SOURCE_KEY] = source

overview = st.session_state.get(OVERVIEW_KEY)
if not isinstance(overview, MarketOverview):
    st.error("行情状态尚未初始化，请点击“刷新行情”。")
    st.stop()

status_col, service_col, quote_col, time_col = st.columns(4)
status_col.metric("Market Engine", _status_text(overview))
service_col.metric("数据适配器", "正常" if overview.bridge_healthy else "异常")
quote_col.metric(
    "行情源",
    provider_name if overview.quote_connected else "未连接",
)
time_col.metric("数据获取时间", overview.fetched_at.strftime("%H:%M:%S"))

if overview.errors:
    with st.expander("数据获取告警", expanded=overview.status != "READY"):
        for error in overview.errors:
            st.warning(error)

st.divider()
_render_indices(overview.indices)

st.divider()
_render_watchlist(overview.watchlist)

st.divider()
_render_kline(engine, symbols)
