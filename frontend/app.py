import streamlit as st
import requests
import time
import os
from datetime import datetime

API_BASE = os.getenv("API_URL", "http://localhost:8000/api/v1")
HEALTH_URL = os.getenv("BACKEND_URL", "http://localhost:8000/health")

st.set_page_config(
    page_title="Analysis Console",
    page_icon="⚙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Session state init
for key, default in [
    ("workflow_id", None),
    ("logs", []),
    ("submitted_at", None),
]:
    if key not in st.session_state:
        st.session_state[key] = default


# ── API helpers ───────────────────────────────────────────────────────────────

def backend_healthy() -> bool:
    try:
        return requests.get(HEALTH_URL, timeout=2).status_code == 200
    except Exception:
        return False


def submit_analysis(payload: dict) -> str | None:
    try:
        r = requests.post(f"{API_BASE}/analyze", json=payload, timeout=10)
        r.raise_for_status()
        return r.json().get("workflow_id")
    except Exception as e:
        st.error(f"Submit failed: {e}")
        return None


def get_status(workflow_id: str) -> dict | None:
    try:
        r = requests.get(f"{API_BASE}/workflow/{workflow_id}", timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def get_logs(workflow_id: str) -> list[dict]:
    try:
        r = requests.get(f"{API_BASE}/logs/{workflow_id}/history", timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception:
        return []


def get_trace(workflow_id: str) -> list[dict]:
    try:
        r = requests.get(f"{API_BASE}/workflow/{workflow_id}/trace", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return []


def get_report(workflow_id: str) -> dict | None:
    try:
        r = requests.get(f"{API_BASE}/report/{workflow_id}", timeout=5)
        if r.status_code == 202:
            return None  # still running
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


# ── Workflow graph (DOT format) ───────────────────────────────────────────────

_STATUS_COLORS = {
    "completed": "#90ee90",
    "running":   "#87ceeb",
    "failed":    "#f08080",
    "waiting":   "#d3d3d3",
    "skipped":   "#d3d3d3",
}

AGENT_ORDER = ["orchestrator", "research", "memory", "strategy", "critic", "planner", "qa", "report"]


def build_dot(agent_statuses: dict) -> str:
    lines = [
        'digraph workflow {',
        '  rankdir=LR;',
        '  node [shape=box fontname="monospace" fontsize=11 style=filled margin="0.2,0.1"];',
        '  edge [fontsize=9];',
    ]
    for agent in AGENT_ORDER:
        raw = agent_statuses.get(agent, "waiting")
        color = _STATUS_COLORS.get(raw, "#d3d3d3")
        lines.append(f'  {agent} [label="{agent}" fillcolor="{color}"];')

    for a, b in zip(AGENT_ORDER, AGENT_ORDER[1:]):
        lines.append(f'  {a} -> {b};')

    lines.append('  critic -> strategy [label="retry" style=dashed color="#cc4400" constraint=false];')
    lines.append('}')
    return '\n'.join(lines)


# ── Sidebar ───────────────────────────────────────────────────────────────────

def render_sidebar(status_data: dict | None):
    st.sidebar.title("⚙ Console")

    healthy = backend_healthy()
    if healthy:
        st.sidebar.success("Backend: connected")
    else:
        st.sidebar.error("Backend: unreachable")

    if status_data:
        st.sidebar.markdown("---")
        st.sidebar.markdown("**Workflow**")
        wf_status = status_data.get("status", "unknown")
        st.sidebar.text(f"Status: {wf_status.upper()}")
        st.sidebar.text(f"ID: {status_data['workflow_id'][:16]}…")

        if st.session_state.submitted_at:
            elapsed = int(time.time() - st.session_state.submitted_at)
            st.sidebar.text(f"Elapsed: {elapsed}s")

        critic_iter = status_data.get("critic_iterations", 0)
        if critic_iter > 0:
            st.sidebar.text(f"Critic reruns: {critic_iter}")

        st.sidebar.markdown("---")
        st.sidebar.markdown("**Resource usage**")
        tokens = status_data.get("total_tokens", 0)
        cost = status_data.get("total_cost_usd", 0.0)
        st.sidebar.metric("Tokens", f"{tokens:,}")
        st.sidebar.metric("Est. cost", f"${cost:.4f}")

    st.sidebar.markdown("---")
    if st.session_state.workflow_id:
        if st.sidebar.button("↩ New analysis"):
            st.session_state.workflow_id = None
            st.session_state.logs = []
            st.session_state.submitted_at = None
            st.rerun()


# ── Input form ────────────────────────────────────────────────────────────────

def render_input_form():
    st.title("Business Analysis Console")
    st.caption("Runs a multi-stage agent workflow: research → strategy → critique → planning → report.")
    st.markdown("---")

    with st.form("analysis_form"):
        col1, col2 = st.columns(2)
        with col1:
            company_desc = st.text_area(
                "Company description *",
                placeholder="What does the company do, what problem does it solve?",
                height=100,
            )
        with col2:
            product_details = st.text_area(
                "Product / service details *",
                placeholder="Describe the product, its key features and current stage.",
                height=100,
            )

        col1, col2 = st.columns(2)
        with col1:
            target_audience = st.text_input(
                "Target audience *",
                placeholder="e.g. SMB SaaS companies, enterprise procurement teams",
            )
        with col2:
            goals = st.text_input(
                "Goals *",
                placeholder="e.g. reach 100 customers in 12 months, reduce churn below 5%",
            )

        constraints = st.text_area(
            "Constraints (optional)",
            placeholder="Budget limits, geographic focus, regulatory requirements, etc.",
            height=60,
        )

        submitted = st.form_submit_button("▶  Run analysis", use_container_width=True)

    if submitted:
        missing = [f for f, v in [
            ("company description", company_desc),
            ("product details", product_details),
            ("target audience", target_audience),
            ("goals", goals),
        ] if not v.strip()]
        if missing:
            st.error(f"Required: {', '.join(missing)}")
            return

        payload = {
            "business_input": {
                "company_description": company_desc.strip(),
                "product_details": product_details.strip(),
                "target_audience": target_audience.strip(),
                "goals": goals.strip(),
                "constraints": constraints.strip() or None,
            },
            "priority": "normal",
        }
        with st.spinner("Submitting…"):
            wid = submit_analysis(payload)
        if wid:
            st.session_state.workflow_id = wid
            st.session_state.logs = []
            st.session_state.submitted_at = time.time()
            st.rerun()


# ── Status tab ────────────────────────────────────────────────────────────────

def render_status(status_data: dict):
    status = status_data.get("status", "unknown")
    progress = status_data.get("progress_pct", 0) / 100.0
    current = status_data.get("current_agent", "")
    agent_statuses = status_data.get("agent_statuses", {})

    if status == "completed":
        st.success("Workflow completed")
    elif status == "failed":
        err = status_data.get("error", "")
        st.error(f"Workflow failed: {err}")
    elif status == "running":
        st.info(f"Running — current agent: **{current}**")
    else:
        st.info(f"Status: {status}")

    st.progress(progress, text=f"{int(progress * 100)}%")

    st.markdown("#### Agent pipeline")
    st.graphviz_chart(build_dot(agent_statuses))

    cols = st.columns(len(AGENT_ORDER))
    for col, agent in zip(cols, AGENT_ORDER):
        raw = agent_statuses.get(agent, "waiting")
        with col:
            if raw == "completed":
                col.success(f"✓ {agent}", icon=None)
            elif raw == "running":
                col.info(f"▶ {agent}", icon=None)
            elif raw == "failed":
                col.error(f"✗ {agent}", icon=None)
            else:
                col.caption(f"○ {agent}")


# ── Logs tab ──────────────────────────────────────────────────────────────────

def render_logs(workflow_id: str):
    logs = get_logs(workflow_id)
    st.session_state.logs = logs

    if not logs:
        st.info("No log entries yet.")
        return

    st.caption(f"{len(logs)} entries")

    with st.container(height=500, border=True):
        for entry in logs:
            agent = entry.get("agent", "system")
            msg = entry.get("message", "")
            status = entry.get("status", "")
            ts_raw = entry.get("timestamp", "")
            tokens = entry.get("tokens_used") or 0
            dur = entry.get("duration_ms")
            iteration = entry.get("iteration")

            try:
                ts = datetime.fromisoformat(ts_raw).strftime("%H:%M:%S")
            except Exception:
                ts = ts_raw[:8] if ts_raw else ""

            suffix_parts = []
            if tokens:
                suffix_parts.append(f"{tokens}tok")
            if dur:
                suffix_parts.append(f"{dur}ms")
            if iteration:
                suffix_parts.append(f"iter={iteration}")
            suffix = "  " + "  ".join(suffix_parts) if suffix_parts else ""

            line = f"[{ts}] {agent:<14} {status:<10} {msg}{suffix}"

            if status == "failed":
                st.code(line, language=None)
            else:
                st.text(line)


# ── Observability tab ─────────────────────────────────────────────────────────

def render_observability(workflow_id: str):
    spans = get_trace(workflow_id)

    if not spans:
        st.info("No trace data yet. Spans are recorded as each agent completes.")
        return

    st.markdown("#### Per-agent latency")

    total_duration = sum(s.get("duration_ms", 0) for s in spans)
    st.caption(f"Total agent time: {total_duration:,}ms  ({total_duration / 1000:.1f}s)")

    # Gantt-style bar chart using progress bars
    max_dur = max((s.get("duration_ms", 1) for s in spans), default=1)

    for span in spans:
        agent = span.get("agent", "?")
        dur = span.get("duration_ms", 0)
        tokens = span.get("tokens", 0)
        cost = span.get("cost_usd", 0.0)
        model = span.get("model") or ""
        status = span.get("status", "")
        iteration = span.get("iteration")

        label_parts = [f"{dur:,}ms"]
        if tokens:
            label_parts.append(f"{tokens}tok")
        if cost:
            label_parts.append(f"${cost:.5f}")
        if model:
            label_parts.append(model.split("/")[-1])
        if iteration:
            label_parts.append(f"iter={iteration}")
        label = "  ·  ".join(label_parts)

        col1, col2 = st.columns([1, 4])
        with col1:
            color = "🟢" if status == "completed" else ("🔴" if status == "failed" else "⚪")
            st.text(f"{color} {agent}")
        with col2:
            pct = min(dur / max_dur, 1.0) if max_dur else 0
            st.progress(pct, text=label)

    st.markdown("---")
    st.markdown("#### Span details")
    st.dataframe(
        [
            {
                "agent": s.get("agent"),
                "status": s.get("status"),
                "duration_ms": s.get("duration_ms"),
                "tokens": s.get("tokens"),
                "cost_usd": round(s.get("cost_usd", 0), 6),
                "model": s.get("model"),
                "iteration": s.get("iteration"),
            }
            for s in spans
        ],
        use_container_width=True,
        hide_index=True,
    )


# ── Report tab ────────────────────────────────────────────────────────────────

def render_report(workflow_id: str, status: str):
    if status in ("pending", "running"):
        st.info("Report will be available once the workflow completes.")
        return

    report_data = get_report(workflow_id)
    if not report_data:
        if status == "failed":
            st.error("Workflow failed — no report generated.")
        else:
            st.warning("Report not yet available.")
        return

    report_md = report_data.get("report_markdown", "")
    if not report_md:
        st.warning("Report is empty.")
        return

    sections = []
    current_header = None
    current_body: list[str] = []

    for line in report_md.split("\n"):
        if line.startswith("## "):
            if current_header is not None:
                sections.append((current_header, "\n".join(current_body)))
            current_header = line[3:].strip()
            current_body = []
        elif line.startswith("# ") and not sections and current_header is None:
            st.markdown(line)
        else:
            current_body.append(line)

    if current_header is not None:
        sections.append((current_header, "\n".join(current_body)))

    if sections:
        for i, (header, body) in enumerate(sections):
            with st.expander(header, expanded=(i == 0)):
                st.markdown(body)
    else:
        st.markdown(report_md)

    st.markdown("---")
    col1, col2 = st.columns([2, 1])
    with col1:
        st.download_button(
            label="Download report (.md)",
            data=report_md,
            file_name=f"report_{workflow_id[:8]}.md",
            mime="text/markdown",
        )
    with col2:
        total_tok = report_data.get("total_tokens", 0)
        cost = report_data.get("total_cost_usd", 0.0)
        st.caption(f"{total_tok:,} tokens  ·  ${cost:.4f}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if not st.session_state.workflow_id:
        render_sidebar(None)
        if not backend_healthy():
            st.error("Backend not reachable. Start FastAPI on http://localhost:8000")
            st.stop()
        render_input_form()
        return

    workflow_id = st.session_state.workflow_id
    status_data = get_status(workflow_id)

    render_sidebar(status_data)

    wf_status = status_data.get("status", "unknown") if status_data else "unknown"

    st.title("Analysis Console")
    st.caption(f"Workflow `{workflow_id}`")

    tab1, tab2, tab3, tab4 = st.tabs(["Status", "Logs", "Observability", "Report"])

    with tab1:
        if status_data:
            render_status(status_data)
        else:
            st.warning("Cannot reach backend.")

    with tab2:
        render_logs(workflow_id)

    with tab3:
        render_observability(workflow_id)

    with tab4:
        render_report(workflow_id, wf_status)

    if wf_status == "running":
        time.sleep(3)
        st.rerun()
    elif wf_status in ("completed", "failed"):
        st.markdown("---")
        if st.button("↩ Start new analysis"):
            st.session_state.workflow_id = None
            st.session_state.logs = []
            st.session_state.submitted_at = None
            st.rerun()


if __name__ == "__main__":
    main()
