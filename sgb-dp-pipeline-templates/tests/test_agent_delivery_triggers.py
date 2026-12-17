"""Tests for agent-delivery.yml PR preview triggers and deploy.yml summary logging (AB#57098)."""

from pathlib import Path
import re
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_DELIVERY_YML = REPO_ROOT / "pipelines" / "agent-delivery.yml"
DEPLOY_YML = REPO_ROOT / "agents" / "deploy.yml"


def _load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _split_args(raw: str) -> list[str]:
    args: list[str] = []
    depth = 0
    in_quote = False
    start = 0
    for i, ch in enumerate(raw):
        if ch == "'" and (i == 0 or raw[i - 1] != "\\"):
            in_quote = not in_quote
        elif not in_quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                args.append(raw[start:i].strip())
                start = i + 1
    args.append(raw[start:].strip())
    return args


def _eval_ado_expr(expr: str, ctx: dict):
    expr = expr.strip()
    if expr.startswith("'") and expr.endswith("'"):
        return expr[1:-1]
    if expr in ("true", "True"):
        return True
    if expr in ("false", "False"):
        return False
    if expr.startswith("parameters."):
        return ctx["parameters"][expr[len("parameters."):]]
    if expr.startswith("variables["):
        key = expr[len("variables["):-1].strip().strip("'")
        return ctx["variables"].get(key, "")
    if expr.startswith("dependencies."):
        m = re.match(r"dependencies\..*?outputs\['([^']+)'\]", expr)
        assert m, f"Unsupported dependencies expression: {expr}"
        return ctx["outputs"].get(m.group(1), "")

    m = re.match(r"^([a-zA-Z0-9_]+)\((.*)\)$", expr, re.DOTALL)
    assert m, f"Cannot parse ADO expression: {expr}"
    fn, inner = m.group(1), m.group(2).strip()
    if fn == "succeeded":
        return ctx["succeeded"]
    args = [_eval_ado_expr(a, ctx) for a in _split_args(inner)]
    if fn == "and":
        return all(bool(a) for a in args)
    if fn == "or":
        return any(bool(a) for a in args)
    if fn == "eq":
        return args[0] == args[1]
    if fn == "ne":
        return args[0] != args[1]
    raise AssertionError(f"Unsupported ADO function: {fn}")


def _substitute_params(expr: str, params: dict) -> str:
    def _repl(m):
        val = params[m.group(1)]
        if isinstance(val, bool):
            return "true" if val else "false"
        return str(val)

    return re.sub(r"\$\{\{\s*parameters\.([a-zA-Z0-9_]+)\s*\}\}", _repl, expr)


def _eval_stage2(params: dict, ctx: dict) -> tuple[str, bool]:
    ctx = {**ctx, "parameters": params}
    data = yaml.safe_load(_load_text(AGENT_DELIVERY_YML))
    deploy_block = next(
        s["${{ if eq(parameters.action, 'deploy') }}"]
        for s in data["stages"]
        if isinstance(s, dict) and "${{ if eq(parameters.action, 'deploy') }}" in s
    )
    prod_entry, else_entry = deploy_block[-2], deploy_block[-1]

    prod_if_key = next(iter(prod_entry.keys()))
    prod_if_expr = re.match(r"^\$\{\{\s*if\s+(.*)\s*\}\}$", prod_if_key).group(1)
    if _eval_ado_expr(_substitute_params(prod_if_expr, params), ctx):
        stage = next(
            s for s in prod_entry[prod_if_key]
            if isinstance(s, dict) and s.get("stage") == "DeployAgent"
        )
        cond = _substitute_params(stage["condition"], params)
        return "prod", bool(_eval_ado_expr(cond, ctx))

    stage = else_entry["${{ else }}"][0]
    for k, v in stage.items():
        if k.startswith("${{ if "):
            cond_expr = re.match(r"^\$\{\{\s*if\s+(.*)\s*\}\}$", k).group(1)
            if _eval_ado_expr(_substitute_params(cond_expr, params), ctx):
                cond = _substitute_params(v["condition"], params)
                return params["environmentName"], bool(_eval_ado_expr(cond, ctx))
    cond = _substitute_params(stage["${{ else }}"]["condition"], params)
    return params["environmentName"], bool(_eval_ado_expr(cond, ctx))


def _base_params(**overrides) -> dict:
    p = {
        "useDevelopBranch": True,
        "autoDeployProdOnMain": False,
        "devBranch": "develop",
        "devReviewMode": "advisory",
        "prodReviewMode": "mandatory",
        "environmentName": "dev",
    }
    p.update(overrides)
    return p


def _base_ctx(reason: str, source_branch: str, target_branch: str = "", **output_overrides) -> dict:
    outputs = {
        "check_and_test.detect_target.HasDeployableChange": "true",
        "check_and_test.pr_review.ReviewVerdict": "CLEAR_PASS",
    }
    outputs.update(output_overrides)
    return {
        "succeeded": True,
        "variables": {
            "Build.Reason": reason,
            "Build.SourceBranch": source_branch,
            "System.PullRequest.TargetBranch": target_branch,
        },
        "outputs": outputs,
    }


def test_agent_delivery_parses_as_yaml():
    data = yaml.safe_load(_load_text(AGENT_DELIVERY_YML))
    assert "parameters" in data
    assert "stages" in data


def test_pr_to_develop_does_not_gate_on_manual_validation():
    text = _load_text(AGENT_DELIVERY_YML)
    assert "approve_ambiguous_dev_deploy" not in text
    assert "task: ManualValidation@1" not in text


def test_stage2_trigger_matrix_with_rendered_conditions():
    # PR -> develop in advisory/off deploys regardless of AI verdict when CheckAndTest succeeds
    for mode in ("advisory", "off"):
        for verdict in ("CLEAR_PASS", "AMBIGUOUS_ESCALATE_HUMAN", "CLEAR_FAIL", "SKIPPED_OFF"):
            env, runs = _eval_stage2(
                _base_params(devReviewMode=mode),
                _base_ctx("PullRequest", "refs/heads/feat/x", "refs/heads/develop", **{
                    "check_and_test.pr_review.ReviewVerdict": verdict,
                }),
            )
            assert (env, runs) == ("dev", True), f"Expected PR -> develop to deploy in {mode}/{verdict}"

    # PR -> develop in mandatory mode blocks ambiguous or failing verdicts, allows CLEAR_PASS
    assert _eval_stage2(
        _base_params(devReviewMode="mandatory"),
        _base_ctx("PullRequest", "refs/heads/feat/x", "refs/heads/develop", **{
            "check_and_test.pr_review.ReviewVerdict": "AMBIGUOUS_ESCALATE_HUMAN",
        }),
    ) == ("dev", False)
    assert _eval_stage2(
        _base_params(devReviewMode="mandatory"),
        _base_ctx("PullRequest", "refs/heads/feat/x", "refs/heads/develop", **{
            "check_and_test.pr_review.ReviewVerdict": "CLEAR_PASS",
        }),
    ) == ("dev", True)

    # PR -> develop skips when HasDeployableChange is false or CheckAndTest failed
    assert _eval_stage2(
        _base_params(),
        _base_ctx("PullRequest", "refs/heads/feat/x", "refs/heads/develop", **{
            "check_and_test.detect_target.HasDeployableChange": "false",
        }),
    ) == ("dev", False)
    failed_ctx = _base_ctx("PullRequest", "refs/heads/feat/x", "refs/heads/develop")
    failed_ctx["succeeded"] = False
    assert _eval_stage2(_base_params(), failed_ctx) == ("dev", False)

    # PR -> main skips Stage 2 even if checks succeed
    assert _eval_stage2(
        _base_params(),
        _base_ctx("PullRequest", "refs/heads/develop", "refs/heads/main"),
    ) == ("dev", False)

    # Working-branch push skips Stage 2; push to develop deploys dev; push to main deploys prod
    assert _eval_stage2(_base_params(), _base_ctx("IndividualCI", "refs/heads/feat/x")) == ("dev", False)
    assert _eval_stage2(_base_params(), _base_ctx("IndividualCI", "refs/heads/develop")) == ("dev", True)
    assert _eval_stage2(_base_params(), _base_ctx("IndividualCI", "refs/heads/main")) == ("prod", True)

    # PR -> develop skips when superseded by a newer PR commit
    assert _eval_stage2(
        _base_params(),
        _base_ctx("PullRequest", "refs/heads/feat/x", "refs/heads/develop", **{
            "check_and_test.pr_review.ReviewVerdict": "SKIPPED_SUPERSEDED",
        }),
    ) == ("dev", False)

    # Manual runs honor parameters.environmentName
    assert _eval_stage2(_base_params(environmentName="prod"), _base_ctx("Manual", "refs/heads/main")) == ("prod", True)


def test_trunk_based_agent_delivery_matrix():
    """Validate sgb-dp-agents trunk-based flow: PR -> main deploys dev (advisory), Push -> main deploys prod."""
    trunk_params = _base_params(
        useDevelopBranch=False,
        autoDeployProdOnMain=True,
        prodReviewMode="advisory",
    )

    # PR -> main (Draft or Active) in advisory/off deploys to dev across all non-superseded AI verdicts
    for mode in ("advisory", "off"):
        for verdict in ("CLEAR_PASS", "AMBIGUOUS_ESCALATE_HUMAN", "CLEAR_FAIL", "SKIPPED_DRAFT", "SKIPPED_OFF"):
            env, runs = _eval_stage2(
                _base_params(useDevelopBranch=False, autoDeployProdOnMain=True, prodReviewMode=mode),
                _base_ctx("PullRequest", "refs/pull/19099/merge", "refs/heads/main", **{
                    "check_and_test.pr_review.ReviewVerdict": verdict,
                }),
            )
            assert (env, runs) == ("dev", True), f"Expected trunk PR -> main to deploy dev in {mode}/{verdict}"

    # Even if Build.SourceBranch were refs/heads/main on a PullRequest, Stage 2 still targets dev (never prod)
    assert _eval_stage2(
        trunk_params,
        _base_ctx("PullRequest", "refs/heads/main", "refs/heads/main"),
    ) == ("dev", True)

    # Superseded PR commit, non-deployable PR, or failing CheckAndTest blocks dev preview deploy
    assert _eval_stage2(
        trunk_params,
        _base_ctx("PullRequest", "refs/pull/19099/merge", "refs/heads/main", **{
            "check_and_test.pr_review.ReviewVerdict": "SKIPPED_SUPERSEDED",
        }),
    ) == ("dev", False)
    assert _eval_stage2(
        trunk_params,
        _base_ctx("PullRequest", "refs/pull/19099/merge", "refs/heads/main", **{
            "check_and_test.detect_target.HasDeployableChange": "false",
        }),
    ) == ("dev", False)
    failed_pr = _base_ctx("PullRequest", "refs/pull/19099/merge", "refs/heads/main")
    failed_pr["succeeded"] = False
    assert _eval_stage2(trunk_params, failed_pr) == ("dev", False)

    # If prodReviewMode is mandatory on trunk, PR -> main requires CLEAR_PASS before dev deploy
    assert _eval_stage2(
        _base_params(useDevelopBranch=False, autoDeployProdOnMain=True, prodReviewMode="mandatory"),
        _base_ctx("PullRequest", "refs/pull/19099/merge", "refs/heads/main", **{
            "check_and_test.pr_review.ReviewVerdict": "AMBIGUOUS_ESCALATE_HUMAN",
        }),
    ) == ("dev", False)
    assert _eval_stage2(
        _base_params(useDevelopBranch=False, autoDeployProdOnMain=True, prodReviewMode="mandatory"),
        _base_ctx("PullRequest", "refs/pull/19099/merge", "refs/heads/main", **{
            "check_and_test.pr_review.ReviewVerdict": "CLEAR_PASS",
        }),
    ) == ("dev", True)

    # Working-branch pushes (including dormant develop) run checks only — zero deploys
    assert _eval_stage2(trunk_params, _base_ctx("IndividualCI", "refs/heads/feat/order-fix")) == ("dev", False)
    assert _eval_stage2(trunk_params, _base_ctx("IndividualCI", "refs/heads/develop")) == ("dev", False)

    # Merge / push to main promotes directly to prod (never dev) when HasDeployableChange=true
    assert _eval_stage2(trunk_params, _base_ctx("IndividualCI", "refs/heads/main")) == ("prod", True)
    assert _eval_stage2(trunk_params, _base_ctx("BatchedCI", "refs/heads/main")) == ("prod", True)
    assert _eval_stage2(
        trunk_params,
        _base_ctx("IndividualCI", "refs/heads/main", **{
            "check_and_test.detect_target.HasDeployableChange": "false",
        }),
    ) == ("prod", False)

    # Manual runs on main honor parameters.environmentName (dev or prod)
    assert _eval_stage2(
        _base_params(useDevelopBranch=False, autoDeployProdOnMain=True, environmentName="dev"),
        _base_ctx("Manual", "refs/heads/main"),
    ) == ("dev", True)
    assert _eval_stage2(
        _base_params(useDevelopBranch=False, autoDeployProdOnMain=True, environmentName="prod"),
        _base_ctx("Manual", "refs/heads/main"),
    ) == ("prod", True)

    # Legacy default (useDevelopBranch=False, autoDeployProdOnMain=False):
    # Push -> main deploys dev; PR -> main under default prodReviewMode='mandatory' requires CLEAR_PASS
    legacy_params = _base_params(useDevelopBranch=False, autoDeployProdOnMain=False)
    assert _eval_stage2(legacy_params, _base_ctx("IndividualCI", "refs/heads/main")) == ("dev", True)
    assert _eval_stage2(
        legacy_params,
        _base_ctx("PullRequest", "refs/pull/42/merge", "refs/heads/main", **{
            "check_and_test.pr_review.ReviewVerdict": "CLEAR_PASS",
        }),
    ) == ("dev", True)
    for non_clear in ("AMBIGUOUS_ESCALATE_HUMAN", "SKIPPED_OFF", "SKIPPED_DRAFT", "CLEAR_FAIL"):
        assert _eval_stage2(
            legacy_params,
            _base_ctx("PullRequest", "refs/pull/42/merge", "refs/heads/main", **{
                "check_and_test.pr_review.ReviewVerdict": non_clear,
            }),
        ) == ("dev", False), f"Legacy mandatory PR -> main must block {non_clear}"


def _eval_sync_dev_infra(params: dict, ctx: dict) -> tuple[bool, bool, object]:
    """Return (compiled_in, condition_true, prod_depends_on) for SyncDevInfra on Push -> main."""
    ctx = {**ctx, "parameters": params}
    data = yaml.safe_load(_load_text(AGENT_DELIVERY_YML))
    deploy_block = next(
        s["${{ if eq(parameters.action, 'deploy') }}"]
        for s in data["stages"]
        if isinstance(s, dict) and "${{ if eq(parameters.action, 'deploy') }}" in s
    )
    prod_entry = deploy_block[-2]
    prod_if_key = next(iter(prod_entry.keys()))
    prod_if_expr = re.match(r"^\$\{\{\s*if\s+(.*)\s*\}\}$", prod_if_key).group(1)
    if not _eval_ado_expr(_substitute_params(prod_if_expr, params), ctx):
        return False, False, None

    items = prod_entry[prod_if_key]
    prod_stage = next(s for s in items if isinstance(s, dict) and s.get("stage") == "DeployAgent")
    depends_on = None
    for k, v in prod_stage.items():
        if k.startswith("${{ if "):
            cond_expr = re.match(r"^\$\{\{\s*if\s+(.*)\s*\}\}$", k).group(1)
            if _eval_ado_expr(_substitute_params(cond_expr, params), ctx):
                depends_on = v["dependsOn"]
                break
    if depends_on is None:
        depends_on = prod_stage.get("dependsOn") or prod_stage["${{ else }}"]["dependsOn"]

    sync_if_entry = next((s for s in items if isinstance(s, dict) and "stage" not in s), None)
    if sync_if_entry is None:
        return False, False, depends_on
    sync_if_key = next(iter(sync_if_entry.keys()))
    sync_if_expr = re.match(r"^\$\{\{\s*if\s+(.*)\s*\}\}$", sync_if_key).group(1)
    if not _eval_ado_expr(_substitute_params(sync_if_expr, params), ctx):
        return False, False, depends_on
    sync_stage = sync_if_entry[sync_if_key][0]
    assert sync_stage["stage"] == "SyncDevInfra"
    cond = _substitute_params(sync_stage["condition"], params)
    return True, bool(_eval_ado_expr(cond, ctx)), depends_on


def test_trunk_push_to_main_runs_sync_dev_infra_before_prod():
    trunk_params = _base_params(useDevelopBranch=False, autoDeployProdOnMain=True, prodReviewMode="advisory")

    # Trunk Push -> main with deployable change compiles SyncDevInfra and runs it before DeployAgent (prod)
    compiled, runs, depends_on = _eval_sync_dev_infra(trunk_params, _base_ctx("IndividualCI", "refs/heads/main"))
    assert (compiled, runs) == (True, True)
    assert depends_on == ["CheckAndTest", "SyncDevInfra"]

    # Trunk Push -> main without deployable change skips SyncDevInfra
    compiled, runs, _ = _eval_sync_dev_infra(
        trunk_params,
        _base_ctx("IndividualCI", "refs/heads/main", **{
            "check_and_test.detect_target.HasDeployableChange": "false",
        }),
    )
    assert (compiled, runs) == (True, False)

    # PullRequest and Manual runs never compile SyncDevInfra
    assert _eval_sync_dev_infra(
        trunk_params,
        _base_ctx("PullRequest", "refs/pull/1/merge", "refs/heads/main"),
    )[:2] == (False, False)
    assert _eval_sync_dev_infra(trunk_params, _base_ctx("Manual", "refs/heads/main"))[:2] == (False, False)

    # Multi-branch mode (useDevelopBranch=True) does not compile SyncDevInfra on Push -> main
    compiled_mb, runs_mb, depends_mb = _eval_sync_dev_infra(
        _base_params(useDevelopBranch=True),
        _base_ctx("IndividualCI", "refs/heads/main"),
    )
    assert (compiled_mb, runs_mb) == (False, False)
    assert depends_mb == "CheckAndTest"


def test_trigger_test_suite_is_wired_into_agent_delivery_ci():
    text = _load_text(AGENT_DELIVERY_YML)
    assert "$(templatesRoot)/tests/test_agent_delivery_triggers.py" in text


def test_deploy_yml_logs_preview_status_and_url_summary():
    text = _load_text(DEPLOY_YML)
    assert "Output deployment status & preview URL summary" in text
    assert "Gemini Enterprise" in text
    assert "Preview URL" not in text
    assert "Deployment Status" in text
    assert "##vso[task.uploadsummary]" in text
    assert "https://business.gemini.google/" in text
    assert "Not available (deployment failed before verification)" in text
    assert "listed in the .* Gemini Enterprise app" in text
    assert "grep -Eo 'https://[^[:space:]]+'" not in text

    data = yaml.safe_load(text)
    steps = data["jobs"][0]["strategy"]["runOnce"]["deploy"]["steps"]
    summary_step = next(
        s for s in steps
        if isinstance(s, dict) and s.get("displayName") == "Output deployment status & preview URL summary"
    )
    assert summary_step.get("continueOnError") is True
    env_block = summary_step.get("env") or {}
    assert "AGENT_NAME" not in env_block
    for required_env in (
        "ARTIFACT_STAGING_DIR",
        "AGENT_TEMP_DIR",
        "JOB_STATUS",
        "TARGET_AGENT",
        "ENV_NAME",
        "SLOT_NAME",
        "BUILD_REASON_VAL",
        "SOURCE_BRANCH_VAL",
    ):
        assert required_env in env_block
    script_body = summary_step["script"]
    assert "${AGENT_NAME}" not in script_body
    assert "${TARGET_AGENT}" in script_body
    assert "$(AGENT)" not in script_body
    assert "$(Build.SourceBranch)" not in script_body
    assert "$(Build.Reason)" not in script_body
    assert "${{ parameters." not in script_body


def test_sync_dev_infra_and_templates_avoid_ado_predefined_env_collisions():
    delivery_text = _load_text(AGENT_DELIVERY_YML)
    assert "AGENT_NAME: $(AGENT)" not in delivery_text
    assert "${AGENT_NAME}" not in delivery_text
    assert delivery_text.count("TARGET_AGENT: $(AGENT)") == 2
    assert 'INFRA="${AGENTS_ROOT}/agents/${TARGET_AGENT}/infra"' in delivery_text
    assert 'infra "${TARGET_AGENT}" --env dev --slot "${SLOT_NAME}" --reconcile-iam --run' in delivery_text

    # Predefined Azure Pipelines variables that the task runner injects into every step environment
    # (dot -> underscore, uppercased), overwriting custom env: keys of the same name.
    ado_predefined = {
        "AGENT_BUILDDIRECTORY": "$(Agent.BuildDirectory)",
        "AGENT_HOMEDIRECTORY": "$(Agent.HomeDirectory)",
        "AGENT_ID": "$(Agent.Id)",
        "AGENT_JOBNAME": "$(Agent.JobName)",
        "AGENT_JOBSTATUS": "$(Agent.JobStatus)",
        "AGENT_MACHINENAME": "$(Agent.MachineName)",
        "AGENT_NAME": "$(Agent.Name)",
        "AGENT_OS": "$(Agent.OS)",
        "AGENT_OSARCHITECTURE": "$(Agent.OSArchitecture)",
        "AGENT_TEMPDIRECTORY": "$(Agent.TempDirectory)",
        "AGENT_TOOLSDIRECTORY": "$(Agent.ToolsDirectory)",
        "AGENT_WORKFOLDER": "$(Agent.WorkFolder)",
        "BUILD_ARTIFACTSTAGINGDIRECTORY": "$(Build.ArtifactStagingDirectory)",
        "BUILD_BUILDID": "$(Build.BuildId)",
        "BUILD_BUILDNUMBER": "$(Build.BuildNumber)",
        "BUILD_REASON": "$(Build.Reason)",
        "BUILD_REPOSITORY_ID": "$(Build.Repository.ID)",
        "BUILD_REPOSITORY_NAME": "$(Build.Repository.Name)",
        "BUILD_SOURCEBRANCH": "$(Build.SourceBranch)",
        "BUILD_SOURCEBRANCHNAME": "$(Build.SourceBranchName)",
        "BUILD_SOURCESDIRECTORY": "$(Build.SourcesDirectory)",
        "BUILD_SOURCEVERSION": "$(Build.SourceVersion)",
        "ENVIRONMENT_ID": "$(Environment.Id)",
        "ENVIRONMENT_NAME": "$(Environment.Name)",
        "PIPELINE_WORKSPACE": "$(Pipeline.Workspace)",
        "SYSTEM_ACCESSTOKEN": "$(System.AccessToken)",
        "SYSTEM_COLLECTIONURI": "$(System.CollectionUri)",
        "SYSTEM_DEFAULTWORKINGDIRECTORY": "$(System.DefaultWorkingDirectory)",
        "SYSTEM_OIDCREQUESTURI": "$(System.OidcRequestUri)",
        "SYSTEM_TEAMFOUNDATIONCOLLECTIONURI": "$(System.TeamFoundationCollectionUri)",
        "SYSTEM_TEAMPROJECT": "$(System.TeamProject)",
        "SYSTEM_TEAMPROJECTID": "$(System.TeamProjectId)",
    }

    collisions: list[str] = []
    for yml_path in sorted(REPO_ROOT.rglob("*.yml")):
        in_env = False
        env_indent = 0
        for lineno, line in enumerate(yml_path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if stripped.startswith("env:"):
                in_env = True
                env_indent = indent
                continue
            if not in_env:
                continue
            if not stripped or stripped.startswith("#"):
                continue
            if indent <= env_indent:
                in_env = False
                continue
            key, _, raw_val = stripped.partition(":")
            key_upper = key.strip().upper()
            val = raw_val.strip().strip("'\"")
            if key_upper in ado_predefined and val != ado_predefined[key_upper]:
                collisions.append(f"{yml_path.relative_to(REPO_ROOT)}:{lineno}: {key.strip()}: {val}")

    assert collisions == [], f"Step env: keys collide with Azure Pipelines predefined variables: {collisions}"
