"""SZA — AI Penetration Tester (Red Team)"""
import streamlit as st
from ui.styles import inject_styles
from core.local_db import get_current_workspace_id, get_servers, award_xp, log_activity
from core.ssh_manager import ssh_manager


def _sh_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _count_lines(text: str) -> int:
    if not text:
        return 0
    return len([line for line in text.splitlines() if line.strip()])


def render_redteam_view():
    inject_styles()
    st.markdown("<h2 style='color:#ef4444;'>🧨 AI Red Team (Live Probe)</h2>", unsafe_allow_html=True)
    st.markdown("Run real security probes over SSH against your application source path.")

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
    app_path = st.text_input("Application Source Path", value="/srv/app")

    if st.button("🔍 Run Red Team Scan", type="primary", use_container_width=True):
        try:
            safe_path = _sh_quote(app_path.strip())
            check_path = ssh_manager.execute_on_server(server_id, f"test -d {safe_path} && echo OK || echo MISSING", timeout=20)
            if "OK" not in (check_path.get("stdout") or ""):
                st.error(f"Path not found on server: {app_path}")
                return

            with st.status("Running live probes...", expanded=True) as status:
                status.write("Scanning for SQL injection anti-patterns...")
                sqli_cmd = (
                    f"grep -RInE \"execute\\(f?['\\\"][^\\n]*select|select[^\\n]*\\+|format\\([^\\n]*select\" "
                    f"{safe_path} 2>/dev/null | head -50"
                )
                sqli = ssh_manager.execute_on_server(server_id, sqli_cmd, timeout=60)

                status.write("Scanning for hardcoded secrets...")
                secrets_cmd = (
                    f"grep -RInE \"(api[_-]?key|secret|password)\\s*=\\s*['\\\"][^'\\\"]+['\\\"]\" "
                    f"{safe_path} 2>/dev/null | head -50"
                )
                secrets = ssh_manager.execute_on_server(server_id, secrets_cmd, timeout=60)

                status.write("Scanning for world-writable files...")
                perms_cmd = f"find {safe_path} -type f -perm -0002 2>/dev/null | head -50"
                perms = ssh_manager.execute_on_server(server_id, perms_cmd, timeout=60)

                status.write("Checking optional Trivy filesystem scan...")
                trivy_cmd = (
                    f"command -v trivy >/dev/null 2>&1 && "
                    f"trivy fs --severity HIGH,CRITICAL --quiet {safe_path} 2>/dev/null | head -80 || "
                    f"echo TRIVY_NOT_AVAILABLE"
                )
                trivy = ssh_manager.execute_on_server(server_id, trivy_cmd, timeout=120)
                status.update(label="✅ Red team probes completed", state="complete", expanded=False)

            sqli_out = sqli.get("stdout", "")
            secrets_out = secrets.get("stdout", "")
            perms_out = perms.get("stdout", "")
            trivy_out = trivy.get("stdout", "")

            sqli_count = _count_lines(sqli_out)
            secrets_count = _count_lines(secrets_out)
            perms_count = _count_lines(perms_out)
            trivy_count = 0 if "TRIVY_NOT_AVAILABLE" in trivy_out else _count_lines(trivy_out)
            total_findings = sqli_count + secrets_count + perms_count + trivy_count

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("SQLi Signals", sqli_count)
            col2.metric("Hardcoded Secrets", secrets_count)
            col3.metric("Weak File Perms", perms_count)
            col4.metric("Trivy Findings", trivy_count)

            if total_findings > 0:
                st.error(f"🚨 Total findings: {total_findings}")
            else:
                st.success("✅ No issues detected by current probes.")

            with st.expander("SQL Injection Signals", expanded=sqli_count > 0):
                st.code(sqli_out or "No suspicious SQL construction patterns found.", language="bash")
            with st.expander("Hardcoded Secrets", expanded=secrets_count > 0):
                st.code(secrets_out or "No obvious hardcoded secrets found.", language="bash")
            with st.expander("World-Writable Files", expanded=perms_count > 0):
                st.code(perms_out or "No world-writable files found in target path.", language="bash")
            with st.expander("Trivy Output", expanded=trivy_count > 0):
                if "TRIVY_NOT_AVAILABLE" in trivy_out:
                    st.info("Trivy is not installed on target server.")
                else:
                    st.code(trivy_out or "No Trivy findings.", language="bash")

            if sqli_count > 0:
                st.markdown("### Suggested Patch Pattern")
                st.code(
                    """- cursor.execute(f"SELECT * FROM users WHERE username = '{payload['username']}'")
+ cursor.execute("SELECT * FROM users WHERE username = %s", (payload['username'],))""",
                    language="diff",
                )

            log_activity(
                ws_id,
                "redteam_scan",
                detail=f"Red-team probe completed on {selected_label}: {total_findings} findings",
                tool_name="security",
                server_id=server_id,
                raw_output=(sqli_out + "\n" + secrets_out + "\n" + perms_out + "\n" + trivy_out)[:2000],
            )
            if total_findings == 0:
                award_xp(ws_id, 150)
            else:
                award_xp(ws_id, 60)
        except Exception as e:
            st.error(f"Scan failed: {e}")
