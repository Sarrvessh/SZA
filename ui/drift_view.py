"""SZA — Kill Drift (Terraform Auto-Remediation)"""
import streamlit as st
from ui.styles import inject_styles
from core.local_db import get_current_workspace_id, get_servers, award_xp, log_activity
from core.ssh_manager import ssh_manager


def _sh_quote(value: str) -> str:
  return "'" + value.replace("'", "'\"'\"'") + "'"


def _run_remote(server_id: str, command: str, timeout: int = 300) -> dict:
  return ssh_manager.execute_on_server(server_id, command, timeout=timeout)


def render_drift_view():
  inject_styles()
  st.markdown("<h2 style='color:#00f0ff;'>🛠️ Terraform Drift Monitor</h2>", unsafe_allow_html=True)
  st.markdown("Run real drift detection remotely with `terraform plan -detailed-exitcode`, then optionally remediate using `terraform apply`.")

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

  terraform_dir = st.text_input("Terraform Directory (on remote server)", value="/opt/infrastructure")
  var_file = st.text_input("Optional tfvars file path", value="")
  extra_plan_args = st.text_input("Optional extra plan args", value="")

  st.caption("Terraform detailed exit codes: 0 = no drift, 2 = drift detected, 1 = error")

  plan_key = f"drift_plan_result_{server_id}"
  apply_key = f"drift_apply_result_{server_id}"

  if st.button("🔍 Run Drift Detection", type="primary", use_container_width=True):
    safe_dir = _sh_quote(terraform_dir.strip())
    cmd = f"cd {safe_dir} && terraform plan -detailed-exitcode -no-color"
    if var_file.strip():
      cmd += f" -var-file={_sh_quote(var_file.strip())}"
    if extra_plan_args.strip():
      cmd += f" {extra_plan_args.strip()}"

    with st.spinner("Running terraform plan on remote server..."):
      try:
        result = _run_remote(server_id, cmd, timeout=600)
        st.session_state[plan_key] = result
        log_activity(
          ws_id,
          "drift_plan",
          detail=f"Terraform plan executed on {selected_label}",
          tool_name="terraform",
          server_id=server_id,
          raw_output=(result.get("stdout", "") + "\n" + result.get("stderr", ""))[:2000],
        )
      except Exception as e:
        st.error(f"Plan execution failed: {e}")

  plan_result = st.session_state.get(plan_key)
  if plan_result:
    st.markdown("---")
    exit_code = int(plan_result.get("exit_code", 1))
    if exit_code == 0:
      st.success("✅ No drift detected. Live state matches Terraform configuration.")
    elif exit_code == 2:
      st.error("🚨 Drift detected. Terraform reported changes between desired and live state.")
    else:
      st.warning("⚠️ Terraform plan returned an error. Review stderr output below.")

    with st.expander("Plan Output", expanded=True):
      st.code(plan_result.get("stdout", "") or "(no stdout)", language="bash")
      if plan_result.get("stderr"):
        st.code(plan_result.get("stderr", ""), language="bash")

    if exit_code == 2:
      st.markdown("### Remediation")
      confirm = st.checkbox(
        "I confirm applying Terraform changes to remediate drift on this environment.",
        key=f"confirm_apply_{server_id}",
      )
      if st.button("🧨 Apply Terraform (Auto-Remediation)", use_container_width=True):
        if not confirm:
          st.error("Confirmation required before apply.")
        else:
          safe_dir = _sh_quote(terraform_dir.strip())
          apply_cmd = f"cd {safe_dir} && terraform apply -auto-approve -no-color"
          if var_file.strip():
            apply_cmd += f" -var-file={_sh_quote(var_file.strip())}"

          with st.spinner("Applying Terraform remediation..."):
            try:
              apply_result = _run_remote(server_id, apply_cmd, timeout=900)
              st.session_state[apply_key] = apply_result
              if int(apply_result.get("exit_code", 1)) == 0:
                award_xp(ws_id, 150)
                log_activity(
                  ws_id,
                  "drift_apply",
                  detail=f"Terraform apply completed on {selected_label}",
                  tool_name="terraform",
                  server_id=server_id,
                  raw_output=(apply_result.get("stdout", "") + "\n" + apply_result.get("stderr", ""))[:2000],
                )
                st.success("✅ Drift remediation applied successfully.")
                st.balloons()
              else:
                st.error("Terraform apply failed. Review output below.")
            except Exception as e:
              st.error(f"Apply execution failed: {e}")

  apply_result = st.session_state.get(apply_key)
  if apply_result:
    with st.expander("Apply Output", expanded=False):
      st.code(apply_result.get("stdout", "") or "(no stdout)", language="bash")
      if apply_result.get("stderr"):
        st.code(apply_result.get("stderr", ""), language="bash")
