import tempfile
from pathlib import Path

from generate_agent_registry_tfvars import (
    extract_agent_egress_hostnames,
    extract_agent_iam_bindings,
    extract_agent_services,
)


def test_extract_agent_services_reads_mcp_and_api_tools():
    with tempfile.TemporaryDirectory() as tmp:
        agents_dir = Path(tmp) / "agents"
        agent_dir = agents_dir / "demo_agent"
        agent_dir.mkdir(parents=True)
        (agent_dir / "agent.yaml").write_text(
            """
name: demo_agent
tools:
  mcp:
    - name: docx_templater
      version: 0.1.0
      env_var: DOCX_MCP_URL
  apis:
    - name: crm
      spec: demo_agent/knowledge/apis/crm.yaml
  own: []
  google: []
  agents: []
""".strip()
        )
        services = extract_agent_services(agents_dir)
        assert services == [
            {
                "agent_name": "demo_agent",
                "service_name": "catalog-demo_agent-docx_templater",
                "protocol": "JSONRPC",
                "env_var": "DOCX_MCP_URL",
            },
            {
                "agent_name": "demo_agent",
                "service_name": "catalog-demo_agent-crm",
                "protocol": "HTTP_JSON",
                "env_var": "",
            },
        ]


def test_extract_agent_services_and_egress_hostnames_with_fqdn():
    with tempfile.TemporaryDirectory() as tmp:
        agents_dir = Path(tmp) / "agents"
        agent_dir = agents_dir / "sgb_contract_agent"
        agent_dir.mkdir(parents=True)
        (agent_dir / "agent.yaml").write_text(
            """
name: sgb_contract_agent
display_name: sgb-contract-agent
tools:
  mcp:
    - name: sgb-docx-templater-mcp
      version: 0.1.0
      env_var: DOCX_MCP_URL
      fqdn: sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app
  apis: []
  own: []
  google: []
  agents: []
egress_hostnames:
  - aiplatform.googleapis.com
  - sts.googleapis.com
""".strip()
        )
        services = extract_agent_services(agents_dir)
        assert services == [
            {
                "agent_name": "sgb_contract_agent",
                "service_name": "catalog-sgb-contract-agent-sgb-docx-templater-mcp",
                "protocol": "JSONRPC",
                "env_var": "DOCX_MCP_URL",
                "fqdn": "sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app",
            }
        ]
        egress = extract_agent_egress_hostnames(agents_dir)
        assert egress == ["aiplatform.googleapis.com", "sts.googleapis.com"]


def test_extract_agent_services_resolves_env_specific_fqdn_from_deploy_env():
    with tempfile.TemporaryDirectory() as tmp:
        agents_dir = Path(tmp) / "agents"
        agent_dir = agents_dir / "sgb_contract_agent"
        deploy_dir = agent_dir / "deploy"
        deploy_dir.mkdir(parents=True)
        (agent_dir / "agent.yaml").write_text(
            """
name: sgb_contract_agent
display_name: sgb-contract-agent
tools:
  mcp:
    - name: sgb-docx-templater-mcp
      version: 0.1.0
      env_var: DOCX_MCP_URL
      fqdn: sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app
  apis: []
  own: []
  google: []
  agents: []
""".strip()
        )
        (deploy_dir / "dev.env").write_text(
            "DOCX_MCP_URL=https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app/mcp\n"
        )
        (deploy_dir / "prod.env").write_text(
            "DOCX_MCP_URL=https://sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app/mcp\n"
        )
        dev_services = extract_agent_services(agents_dir, env="dev")
        prod_services = extract_agent_services(agents_dir, env="prod")
        assert dev_services[0]["fqdn"] == "sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app"
        assert prod_services[0]["fqdn"] == "sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app"


def test_extract_agent_services_skips_agents_without_manifest():
    with tempfile.TemporaryDirectory() as tmp:
        agents_dir = Path(tmp) / "agents"
        (agents_dir / "legacy_agent").mkdir(parents=True)
        assert extract_agent_services(agents_dir) == []


def test_extract_agent_iam_bindings_reads_owner_and_user_group():
    with tempfile.TemporaryDirectory() as tmp:
        agents_dir = Path(tmp) / "agents"
        agent_dir = agents_dir / "demo_agent"
        agent_dir.mkdir(parents=True)
        (agent_dir / "agent.yaml").write_text(
            "name: demo_agent\n"
            "owner: grp-sgb-agent-demo-agent\n"
            "user_group: grp-sgb-agent-demo-agent-users\n"
        )
        bindings = extract_agent_iam_bindings(agents_dir)
        assert bindings == [
            {
                "agent_name": "demo_agent",
                "owner_group": "grp-sgb-agent-demo-agent",
                "user_group": "grp-sgb-agent-demo-agent-users",
            }
        ]
