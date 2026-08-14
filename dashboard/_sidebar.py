"""共享侧边栏数据源配置 — 支持 Ubuntu 本机行情与 QMT Bridge。"""

import json
from pathlib import Path

import streamlit as st

_CONFIG_PATH = Path(__file__).parent / ".dashboard_config.json"
_LOCAL_SOURCE = "ubuntu_public"
_BRIDGE_SOURCE = "qmt_bridge"
_SOURCE_LABELS = {
    _LOCAL_SOURCE: "Ubuntu 本机行情（只读）",
    _BRIDGE_SOURCE: "QMT Bridge",
}


def _load_config() -> dict:
    """从本地文件加载上次保存的连接配置。"""
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_config(source: str, host: str, port: int, api_key: str) -> None:
    """将连接配置保存到本地文件。"""
    _CONFIG_PATH.write_text(
        json.dumps(
            {"source": source, "host": host, "port": port, "api_key": api_key},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def render_sidebar():
    """渲染侧边栏连接配置并返回 client（可能为 None）。"""
    cfg = _load_config()

    st.sidebar.title("行情数据源")
    source_values = list(_SOURCE_LABELS)
    configured_source = cfg.get("source", _LOCAL_SOURCE)
    default_index = (
        source_values.index(configured_source)
        if configured_source in source_values
        else 0
    )
    source = st.sidebar.selectbox(
        "运行模式",
        source_values,
        index=default_index,
        format_func=lambda value: _SOURCE_LABELS[value],
        key="_sb_source",
    )

    if st.session_state.get("_client_source") != source:
        st.session_state.pop("client", None)
        st.session_state["connected"] = False
        st.session_state["_client_source"] = source

    if source == _LOCAL_SOURCE:
        from qmt_bridge import TencentMarketClient

        client = st.session_state.get("client")
        if not isinstance(client, TencentMarketClient):
            client = TencentMarketClient()
            st.session_state["client"] = client
        st.session_state["connected"] = True
        st.session_state["health"] = client.health_check()
        if cfg.get("source") != source:
            _save_config(
                source,
                cfg.get("host", "127.0.0.1"),
                int(cfg.get("port", 8000)),
                cfg.get("api_key", ""),
            )
        st.sidebar.success("Ubuntu 本机行情已启用")
        st.sidebar.caption("无需服务地址、端口或 API Key")
        st.sidebar.caption("数据来自腾讯公开行情，仅用于开发和界面验证。")
        return client

    st.sidebar.caption("连接独立运行的 QMT Bridge 服务")
    host = st.sidebar.text_input("服务地址", value=cfg.get("host", "127.0.0.1"), key="_sb_host")
    port = st.sidebar.number_input(
        "端口", value=cfg.get("port", 8000), min_value=1, max_value=65535, step=1, key="_sb_port"
    )
    api_key = st.sidebar.text_input(
        "API Key（交易功能需要）", value=cfg.get("api_key", ""), type="password", key="_sb_api_key"
    )

    if st.sidebar.button("连接 / 刷新", key="_sb_connect"):
        try:
            from qmt_bridge import QMTClient

            client = QMTClient(host, int(port), api_key=api_key)
            health = client.health_check()
            st.session_state["client"] = client
            st.session_state["connected"] = True
            st.session_state["health"] = health
            _save_config(source, host, int(port), api_key)
            st.sidebar.success("连接成功")
        except Exception as e:
            st.session_state["connected"] = False
            st.sidebar.error(f"连接失败: {e}")

    if st.session_state.get("connected"):
        st.sidebar.caption("🟢 已连接")
    else:
        st.sidebar.caption("🔴 未连接 — 请点击「连接 / 刷新」")

    return st.session_state.get("client")


def require_client():
    """渲染侧边栏并要求已连接。未连接时调用 st.stop()。"""
    client = render_sidebar()
    if not st.session_state.get("connected") or client is None:
        st.warning("请先在侧边栏配置连接。")
        st.stop()
    return client
