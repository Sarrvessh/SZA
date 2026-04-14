"""SZA — Zero-Downtime Database Auto-Migrator"""
import base64
import streamlit as st
from ui.styles import inject_styles
from core.local_db import get_current_workspace_id, get_servers, award_xp, log_activity
from core.ssh_manager import ssh_manager


def _sh_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _to_b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def render_migrator_view():
    inject_styles()
    st.markdown("<h2 style='color:#00f0ff;'>🗄️ Safe Database Auto-Migrator</h2>", unsafe_allow_html=True)
    st.markdown("Run real Postgres migrations remotely over SSH using `psql`.")

    ws_id = get_current_workspace_id()
    if not ws_id:
        st.warning("No active workspace. Please log in first.")
        return

    servers = get_servers(ws_id)
    if not servers:
        st.info("No servers connected. Add a server in Remote Servers first.")
        return

    server_map = {f"{s['name']} ({s['host']})": s["id"] for s in servers}
    selected_label = st.selectbox("Target Server", list(server_map.keys()))
    server_id = server_map[selected_label]

    st.markdown("### Migration Inputs")
    database_url = st.text_input(
        "Postgres Connection URL",
        placeholder="postgresql://user:password@host:5432/dbname",
        type="password",
    )

    sql = st.text_area(
        "Migration SQL",
        height=220,
        placeholder=(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_last_login "
            "ON users(last_login);"
        ),
    )

    dry_run = st.checkbox("Dry-run (wrap in transaction and rollback)", value=False)
    confirmed = st.checkbox("I confirmed backup/snapshot and maintenance window requirements.")

    st.caption("Note: `CREATE INDEX CONCURRENTLY` cannot run inside a transaction and will fail in dry-run mode.")

    if st.button("🚀 Execute Migration", type="primary", use_container_width=True):
        if not database_url.strip() or not sql.strip():
            st.error("Database URL and SQL are required.")
            return
        if not confirmed:
            st.error("Please confirm backup/maintenance readiness before executing.")
            return

        with st.status("Executing migration...", expanded=True) as status:
            try:
                status.write("Checking Postgres connectivity...")
                check_cmd = f"psql {_sh_quote(database_url.strip())} -tAc 'SELECT 1'"
                check_res = ssh_manager.execute_on_server(server_id, check_cmd, timeout=30)
                if int(check_res.get("exit_code", 1)) != 0:
                    status.update(label="❌ Connectivity check failed", state="error", expanded=True)
                    st.code(check_res.get("stderr", "") or check_res.get("stdout", ""), language="bash")
                    return

                final_sql = sql.strip()
                if dry_run:
                    final_sql = f"BEGIN;\n{final_sql}\nROLLBACK;"

                status.write("Running SQL via psql...")
                encoded = _to_b64(final_sql)
                run_cmd = (
                    f"echo {_sh_quote(encoded)} | base64 -d | "
                    f"psql {_sh_quote(database_url.strip())} -v ON_ERROR_STOP=1"
                )
                run_res = ssh_manager.execute_on_server(server_id, run_cmd, timeout=900)

                log_activity(
                    ws_id,
                    "db_migration",
                    detail=f"Migration executed on {selected_label} ({'dry-run' if dry_run else 'apply'})",
                    tool_name="postgres",
                    server_id=server_id,
                    raw_output=(run_res.get("stdout", "") + "\n" + run_res.get("stderr", ""))[:2000],
                )

                if int(run_res.get("exit_code", 1)) == 0:
                    award_xp(ws_id, 200 if not dry_run else 75)
                    status.update(
                        label=("✅ Dry-run completed" if dry_run else "✅ Migration completed"),
                        state="complete",
                        expanded=False,
                    )
                    st.success("Migration executed successfully." if not dry_run else "Dry-run succeeded (rolled back).")
                    st.balloons()
                else:
                    status.update(label="❌ Migration failed", state="error", expanded=True)

                with st.expander("Migration Output", expanded=True):
                    st.code(run_res.get("stdout", "") or "(no stdout)", language="bash")
                    if run_res.get("stderr"):
                        st.code(run_res.get("stderr", ""), language="bash")

            except Exception as e:
                status.update(label="❌ Migration execution error", state="error", expanded=True)
                st.error(f"Execution failed: {e}")
