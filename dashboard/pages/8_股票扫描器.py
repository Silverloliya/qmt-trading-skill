"""Read-only stock scanner status, matches and manual scan controls."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dashboard"))

from _sidebar import require_client

from qmt_bridge.scanner import MarketScanner, ScannerStore, load_scanner_config


CONFIG_PATH = ROOT / "config" / "market_scanner.json"


def _database_path(configured: str) -> Path:
    path = Path(configured)
    return path if path.is_absolute() else ROOT / path


def _format_amount(value: float) -> str:
    return f"{float(value) / 100_000_000:.2f} 亿"


def _matches_frame(matches: list[dict]) -> pd.DataFrame:
    rows = []
    for match in matches:
        rows.append(
            {
                "代码": match["symbol"],
                "名称": match["name"],
                "最新价": match["last_price"],
                "涨跌幅(%)": match["change_pct"],
                "成交额": _format_amount(match["amount"]),
                "MA": match["ma_value"],
                "量比": match["volume_ratio"],
                "突破位": match["breakout_level"],
                "命中条件": "；".join(match["reasons"]),
                "触发时间": match["detected_at"],
            }
        )
    return pd.DataFrame(rows)


st.set_page_config(page_title="股票扫描器 - QMT Trading Skill", layout="wide")
st.title("股票扫描器")
st.caption("只读自动盯盘 · 快照粗筛 → 日 K 技术过滤 → SQLite 事件记录")

client = require_client()

try:
    config = load_scanner_config(CONFIG_PATH)
except Exception as exc:
    st.error(f"扫描配置加载失败: {exc}")
    st.stop()

store = ScannerStore(_database_path(config.database))

action_left, action_right, action_help = st.columns([1, 1, 4])
with action_left:
    scan_clicked = st.button("立即扫描一次", type="primary", width="stretch")
with action_right:
    st.button("刷新结果", width="stretch")
with action_help:
    st.caption(
        f"后台间隔 {config.interval_seconds} 秒 · 股票池 {len(config.symbols)} 只 · "
        f"配置文件 {CONFIG_PATH.relative_to(ROOT)}"
    )

if scan_clicked:
    try:
        with st.spinner("正在执行两阶段过滤..."):
            run = MarketScanner(client, config, store).scan_once()
        if run.status == "failed":
            st.error("扫描失败，请查看下方错误信息。")
        elif run.status == "degraded":
            st.warning("扫描完成，但部分股票数据不可用。")
        else:
            st.success(f"扫描完成：找到 {run.matched_count} 只符合全部条件的股票。")
    except Exception as exc:
        st.error(f"扫描执行失败: {exc}")

latest = store.latest_run()
if latest is None:
    st.info("尚无扫描记录。点击“立即扫描一次”，或在终端启动 qmt-scanner。")
else:
    finished_at = datetime.fromisoformat(latest["finished_at"])
    result_age = (datetime.now(finished_at.tzinfo) - finished_at).total_seconds()
    stale = result_age > config.interval_seconds * 2.5
    outside_session = config.market_hours_only and not MarketScanner.is_market_session()
    status_text = {
        "completed": "🟢 完成",
        "degraded": "🟡 部分完成",
        "failed": "🔴 失败",
    }.get(latest["status"], latest["status"])
    if stale and outside_session:
        status_text = "🌙 非交易时段"
    elif stale:
        status_text = "⚪ 结果已过期"
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("扫描状态", status_text)
    c2.metric("股票池", latest["universe_size"])
    c3.metric("粗筛候选", latest["quick_candidates"])
    c4.metric("最终命中", latest["matched_count"])
    c5.metric("完成时间", latest["finished_at"][11:19])

    if stale and not outside_session:
        st.warning("最近结果已超过两个扫描周期，请确认 qmt-scanner 后台进程仍在运行。")

    if latest["errors"]:
        with st.expander("本轮错误", expanded=latest["status"] == "failed"):
            for error in latest["errors"]:
                st.warning(error)

    st.subheader("本轮筛选结果")
    matches = store.latest_matches()
    if matches:
        st.dataframe(
            _matches_frame(matches),
            width="stretch",
            hide_index=True,
            column_config={
                "最新价": st.column_config.NumberColumn(format="%.3f"),
                "涨跌幅(%)": st.column_config.NumberColumn(format="%+.2f%%"),
                "MA": st.column_config.NumberColumn(format="%.3f"),
                "量比": st.column_config.NumberColumn(format="%.2fx"),
                "突破位": st.column_config.NumberColumn(format="%.3f"),
            },
        )
    else:
        st.info("本轮没有股票同时满足全部过滤条件，这是正常结果。")

st.divider()
st.subheader("当前过滤规则")
f1, f2, f3, f4 = st.columns(4)
f1.metric(
    "涨跌幅范围",
    f"{config.min_change_pct:.1f}% ～ {config.max_change_pct:.1f}%",
)
f2.metric("最低成交额", _format_amount(config.min_amount))
f3.metric(
    "均线 / 最低量比",
    f"MA{config.ma_period} / {config.min_volume_ratio:.1f}x",
)
f4.metric("突破周期", f"{config.breakout_period} 日")

with st.expander("查看股票池与后台启动命令"):
    st.write("股票池：", "、".join(config.symbols))
    st.code(
        "source .venv/bin/activate\n"
        "qmt-scanner --config config/market_scanner.json",
        language="bash",
    )
    st.caption(
        "修改 JSON 配置后需要重启后台扫描器。扫描器只读，不包含任何下单代码。"
    )

runs = store.recent_runs(20)
if runs:
    st.subheader("最近扫描")
    run_frame = pd.DataFrame(
        [
            {
                "开始时间": run["started_at"],
                "状态": run["status"],
                "股票池": run["universe_size"],
                "粗筛": run["quick_candidates"],
                "命中": run["matched_count"],
                "错误数": len(run["errors"]),
            }
            for run in runs
        ]
    )
    st.dataframe(run_frame, width="stretch", hide_index=True)
