"""QMT Trading Skill 可视化仪表盘 — 入口页面 + 侧边栏连接配置（调用 QMT Bridge API）。"""

import streamlit as st
from _sidebar import render_sidebar

st.set_page_config(
    page_title="QMT Trading Skill 仪表盘",
    page_icon="📊",
    layout="wide",
)

render_sidebar()

# ── 首页内容 ──────────────────────────────────────────────────────

st.title("QMT Trading Skill 可视化仪表盘")

st.markdown("""
**QMT Trading Skill** 包含 Market Engine、**QMT Bridge** 与 Agent Skills。当前 Ubuntu 第一阶段可直接使用本机只读行情，
无需启动 Bridge；以后接入 Linux xtquant 或 Windows QMT 时可在侧边栏切换数据源。

本仪表盘提供可视化界面，方便浏览行情数据、管理交易、查看系统状态。
""")

st.markdown("---")

col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("Market Dashboard")
    st.markdown("连接状态、主要指数、自选股快照与 K 线")
    st.page_link("pages/1_行情数据.py", label="前往 →")

    st.subheader("股票扫描器")
    st.markdown("自动盯盘、两阶段过滤、事件记录")
    st.page_link("pages/8_股票扫描器.py", label="前往 →")

    st.subheader("板块管理")
    st.markdown("板块列表、成分股查询")
    st.page_link("pages/2_板块管理.py", label="前往 →")

with col2:
    st.subheader("交易日历")
    st.markdown("交易日查询、日期校验、节假日")
    st.page_link("pages/3_交易日历.py", label="前往 →")

    st.subheader("合约信息")
    st.markdown("合约详情、指数权重、期权链、ETF")
    st.page_link("pages/4_合约信息.py", label="前往 →")

with col3:
    st.subheader("数据下载")
    st.markdown("批量下载、快捷下载")
    st.page_link("pages/5_数据下载.py", label="前往 →")

    st.subheader("交易管理")
    st.markdown("下单、撤单、持仓、资产")
    st.page_link("pages/6_交易管理.py", label="前往 →")

st.subheader("系统状态")
st.markdown("健康检查、版本信息、连接状态")
st.page_link("pages/7_系统状态.py", label="前往 →")

# ── 快速状态概览 ──────────────────────────────────────────────────

if st.session_state.get("connected"):
    st.markdown("---")
    st.subheader("快速概览")
    client = st.session_state["client"]
    try:
        c1, c2, c3 = st.columns(3)
        with c1:
            version = client.get_server_version()
            st.metric("运行模式", version)
        with c2:
            provider = getattr(client, "provider_name", "QMT Bridge")
            st.metric("行情适配器", provider)
        with c3:
            status = client.get_connection_status()
            connected = status.get("connected", False) if isinstance(status, dict) else False
            st.metric("数据连接", "已连接" if connected else "未连接")
    except Exception as e:
        st.warning(f"获取概览信息失败: {e}")
