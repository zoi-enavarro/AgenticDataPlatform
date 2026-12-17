# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Google Cloud Dataplex AutoDQ Management Tool.

Declarative YAML-driven management and execution of Google Cloud Dataplex
Data Quality (AutoDQ) scans for Cortex Framework and enterprise data marts.
"""

from __future__ import annotations

import argparse
import logging
import os
import pathlib
import sys
import time
from typing import Any

import yaml
from google.api_core import exceptions
from google.cloud import dataplex_v1
from google.protobuf.field_mask_pb2 import FieldMask

from common.utils import logging as cortex_logging

logger = logging.getLogger("cortex.data_quality")


class DataplexDQSpec:
    """Represents a validated Dataplex AutoDQ specification parsed from YAML."""

    def __init__(
        self,
        raw_data: dict[str, Any],
        file_path: pathlib.Path,
        project_id: str,
        location: str,
    ):
        self.file_path = file_path
        self.project_id = project_id
        self.location = location

        self.scan_id: str = raw_data.get("scan_id", "")
        if not self.scan_id:
            raise ValueError(f"Missing required 'scan_id' in {file_path}")

        self.display_name: str = raw_data.get("display_name", self.scan_id)
        self.description: str = raw_data.get("description", "")

        target = raw_data.get("target", {})
        target_project = target.get("project_id", project_id) or project_id
        target_dataset = target.get("dataset_id", "")
        target_table = target.get("table_id", "")
        if not target_dataset or not target_table:
            raise ValueError(f"Target dataset_id and table_id are required in {file_path}")

        self.target_resource = (
            f"//bigquery.googleapis.com/projects/{target_project}/"
            f"datasets/{target_dataset}/tables/{target_table}"
        )

        self.execution = raw_data.get("execution", {})
        self.catalog_publishing_enabled: bool = raw_data.get("catalog_publishing_enabled", True)
        self.labels: dict[str, str] = {
            k: str(v) for k, v in raw_data.get("labels", {}).items() if v is not None
        }
        self.rules_config: list[dict[str, Any]] = raw_data.get("rules", [])

    def build_dataplex_rules(self) -> list[dataplex_v1.DataQualityRule]:
        """Translates YAML rule configurations into Dataplex DataQualityRule objects."""
        rules: list[dataplex_v1.DataQualityRule] = []

        for r in self.rules_config:
            name = r.get("name")
            dimension = r.get("dimension", "COMPLETENESS").upper()
            rule_type = r.get("type", "").lower()
            column = r.get("column")
            description = r.get("description")
            threshold = r.get("threshold")

            rule_kwargs: dict[str, Any] = {
                "name": name,
                "dimension": dimension,
                "description": description,
            }
            if column:
                rule_kwargs["column"] = column
            if threshold is not None:
                rule_kwargs["threshold"] = float(threshold)

            if rule_type == "non_null":
                rule_kwargs["non_null_expectation"] = (
                    dataplex_v1.DataQualityRule.NonNullExpectation()
                )
            elif rule_type == "range":
                rule_kwargs["range_expectation"] = dataplex_v1.DataQualityRule.RangeExpectation(
                    min_value=str(r.get("min_value", "")),
                    max_value=str(r.get("max_value", "")),
                    strict_min_enabled=bool(r.get("strict_min", False)),
                    strict_max_enabled=bool(r.get("strict_max", False)),
                )
            elif rule_type == "regex":
                rule_kwargs["regex_expectation"] = dataplex_v1.DataQualityRule.RegexExpectation(
                    regex=str(r.get("regex", ""))
                )
            elif rule_type == "set":
                rule_kwargs["set_expectation"] = dataplex_v1.DataQualityRule.SetExpectation(
                    values=[str(v) for v in r.get("values", [])]
                )
            elif rule_type in ("unicity", "uniqueness"):
                rule_kwargs["uniqueness_expectation"] = (
                    dataplex_v1.DataQualityRule.UniquenessExpectation()
                )
            elif rule_type == "row_condition":
                rule_kwargs["row_condition_expectation"] = (
                    dataplex_v1.DataQualityRule.RowConditionExpectation(
                        sql_expression=str(r.get("sql_expression", ""))
                    )
                )
            elif rule_type == "sql_assertion":
                rule_kwargs["sql_assertion"] = dataplex_v1.DataQualityRule.SqlAssertion(
                    sql_statement=str(r.get("sql_statement", ""))
                )
            elif rule_type == "table_condition":
                rule_kwargs["table_condition_expectation"] = (
                    dataplex_v1.DataQualityRule.TableConditionExpectation(
                        sql_expression=str(r.get("sql_expression", ""))
                    )
                )
            else:
                raise ValueError(
                    f"Unsupported rule type '{rule_type}' for rule '{name}' in {self.file_path}"
                )

            rules.append(dataplex_v1.DataQualityRule(**rule_kwargs))

        return rules

    def build_datascan(self) -> dataplex_v1.DataScan:
        """Constructs the complete Dataplex DataScan object."""
        rules = self.build_dataplex_rules()

        dq_spec = dataplex_v1.DataQualitySpec(
            rules=rules,
            catalog_publishing_enabled=self.catalog_publishing_enabled,
        )

        sampling_percent = self.execution.get("sampling_percent")
        if sampling_percent is not None:
            dq_spec.sampling_percent = float(sampling_percent)

        row_filter = self.execution.get("row_filter")
        if row_filter:
            dq_spec.row_filter = str(row_filter)

        trigger_type = str(self.execution.get("trigger", "on_demand")).strip().lower()
        if trigger_type == "on_demand":
            trigger = dataplex_v1.Trigger(on_demand=dataplex_v1.Trigger.OnDemand())
        else:
            trigger = dataplex_v1.Trigger(schedule=dataplex_v1.Trigger.Schedule(cron=trigger_type))

        execution_spec = dataplex_v1.DataScan.ExecutionSpec(trigger=trigger)

        return dataplex_v1.DataScan(
            data=dataplex_v1.DataSource(resource=self.target_resource),
            data_quality_spec=dq_spec,
            execution_spec=execution_spec,
            display_name=self.display_name,
            description=self.description,
            labels=self.labels,
            type_=dataplex_v1.DataScanType.DATA_QUALITY,
        )


class DataplexDQManager:
    """Manages deployment, validation, and execution of Dataplex AutoDQ scans."""

    def __init__(self, project_id: str, location: str):
        self.project_id = project_id
        self.location = location
        self._client: dataplex_v1.DataScanServiceClient | None = None

    @property
    def client(self) -> dataplex_v1.DataScanServiceClient:
        if self._client is None:
            self._client = dataplex_v1.DataScanServiceClient()
        return self._client

    @classmethod
    def from_config_file(
        cls, config_path: pathlib.Path, project_id: str | None = None
    ) -> DataplexDQManager:
        """Initializes manager using the repository's config/config.yaml."""
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

        with open(config_path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        if not project_id:
            # Check product_target or sap_raw dataset projectId from config
            datasets = cfg.get("data", {}).get("datasets", [])
            for ds in datasets:
                if ds.get("id") in ("product_target", "sap_foundation"):
                    project_id = ds.get("projectId")
                    if project_id:
                        break
            project_id = (
                project_id
                or os.environ.get("GOOGLE_CLOUD_PROJECT")
                or cfg.get("buildEnvironment", {}).get("buildProjectId")
            )

        location = cfg.get("data", {}).get("bigQueryLocation", "europe-west3")

        if not project_id:
            raise ValueError(
                "Could not determine GCP project_id from config.yaml or GOOGLE_CLOUD_PROJECT"
            )

        return cls(project_id=project_id, location=location)

    def load_spec_file(self, file_path: pathlib.Path, environment: str = "dev") -> DataplexDQSpec:
        """Parses and substitutes variables in a YAML specification file."""
        with open(file_path, encoding="utf-8") as f:
            raw_text = f.read()

        # Variable substitution
        substitutions = {
            "${project_id}": self.project_id,
            "${location}": self.location,
            "${environment}": environment,
        }
        for placeholder, value in substitutions.items():
            raw_text = raw_text.replace(placeholder, value)

        parsed_yaml = yaml.safe_load(raw_text)
        return DataplexDQSpec(
            raw_data=parsed_yaml,
            file_path=file_path,
            project_id=self.project_id,
            location=self.location,
        )

    def list_spec_files(self, specs_dir: pathlib.Path) -> list[pathlib.Path]:
        """Finds all YAML spec files, excluding template.yaml."""
        files = sorted(specs_dir.glob("*.yaml")) + sorted(specs_dir.glob("*.yml"))
        return [f for f in files if not f.name.startswith("template")]

    def validate_specs(self, spec_paths: list[pathlib.Path]) -> bool:
        """Validates all spec files offline."""
        logger.info(f"Validating {len(spec_paths)} Data Quality specification(s)...")
        all_valid = True
        for path in spec_paths:
            try:
                spec = self.load_spec_file(path)
                rules = spec.build_dataplex_rules()
                spec.build_datascan()
                logger.info(
                    f"  [OK] {path.name} -> scan_id='{spec.scan_id}', "
                    f"target='{spec.target_resource}', rules={len(rules)}, "
                    f"catalog_publishing={spec.catalog_publishing_enabled}"
                )
            except Exception as e:
                logger.error(f"  [FAIL] {path.name}: {e}")
                all_valid = False

        return all_valid

    def deploy_scan(self, spec: DataplexDQSpec) -> str:
        """Idempotently creates or updates a Dataplex Data Quality Scan."""
        parent = f"projects/{self.project_id}/locations/{self.location}"
        scan_name = f"{parent}/dataScans/{spec.scan_id}"
        desired_scan = spec.build_datascan()

        try:
            existing_scan = self.client.get_data_scan(name=scan_name)
            logger.info(f"DataScan '{spec.scan_id}' exists. Updating configuration...")

            existing_scan.data_quality_spec = desired_scan.data_quality_spec
            existing_scan.execution_spec = desired_scan.execution_spec
            existing_scan.display_name = desired_scan.display_name
            existing_scan.description = desired_scan.description
            existing_scan.labels = desired_scan.labels

            update_mask = FieldMask(
                paths=[
                    "data_quality_spec",
                    "execution_spec",
                    "display_name",
                    "description",
                    "labels",
                ]
            )
            operation = self.client.update_data_scan(
                dataplex_v1.UpdateDataScanRequest(data_scan=existing_scan, update_mask=update_mask)
            )
            response = operation.result()
            logger.info(f"Successfully updated DataScan: {response.name}")
            return response.name

        except exceptions.NotFound:
            logger.info(f"DataScan '{spec.scan_id}' does not exist. Creating new scan...")
            operation = self.client.create_data_scan(
                parent=parent,
                data_scan_id=spec.scan_id,
                data_scan=desired_scan,
            )
            response = operation.result()
            logger.info(f"Successfully created DataScan: {response.name}")
            return response.name

    def run_scan(self, scan_id: str, poll_interval: int = 5, timeout_seconds: int = 600) -> bool:
        """Triggers an on-demand scan execution and monitors progress."""
        scan_name = f"projects/{self.project_id}/locations/{self.location}/dataScans/{scan_id}"
        logger.info(f"Triggering on-demand execution for DataScan '{scan_id}'...")

        run_response = self.client.run_data_scan(name=scan_name)
        job = run_response.job
        logger.info(f"Job started: {job.name} (state: {job.state.name})")

        start_time = time.time()
        while time.time() - start_time < timeout_seconds:
            request = dataplex_v1.GetDataScanJobRequest(
                name=job.name,
                view=dataplex_v1.GetDataScanJobRequest.DataScanJobView.FULL,
            )
            current_job = self.client.get_data_scan_job(request=request)
            state_name = current_job.state.name
            logger.info(f"  Job state: {state_name} ({int(time.time() - start_time)}s elapsed)")

            if current_job.state in (
                dataplex_v1.DataScanJob.State.SUCCEEDED,
                dataplex_v1.DataScanJob.State.FAILED,
                dataplex_v1.DataScanJob.State.CANCELLED,
            ):
                if current_job.state == dataplex_v1.DataScanJob.State.SUCCEEDED:
                    dq_result = current_job.data_quality_result
                    passed = dq_result.passed if dq_result else False
                    score = dq_result.score if dq_result else 0.0
                    logger.info(f"Scan finished! Passed: {passed}, Overall Score: {score:.1f}%")
                    if dq_result and dq_result.rules:
                        for r_eval in dq_result.rules:
                            r_status = "PASS" if r_eval.passed else "FAIL"
                            logger.info(
                                f"    [{r_status}] Rule '{r_eval.rule.name}': "
                                f"{r_eval.evaluated_count} evaluated, {r_eval.passed_count} passed"
                            )
                    return passed
                else:
                    logger.error(
                        f"Job finished with state: {state_name}. Error: {current_job.message}"
                    )
                    return False

            time.sleep(poll_interval)

        logger.error(f"Timed out waiting for DataScan job '{job.name}' after {timeout_seconds}s.")
        return False

    def list_scans(self) -> list[dataplex_v1.DataScan]:
        """Lists all DataScans in the target project and location."""
        parent = f"projects/{self.project_id}/locations/{self.location}"
        logger.info(f"Listing DataScans in {parent}...")
        scans: list[dataplex_v1.DataScan] = []
        for scan in self.client.list_data_scans(parent=parent):
            scans.append(scan)
            logger.info(f"  - {scan.name} (type: {scan.type_.name}, state: {scan.state.name})")
        return scans


def main(args: list[str] | None = None) -> int:
    """CLI entrypoint for cortex-dq."""
    cortex_logging.setup_logging()

    parser = argparse.ArgumentParser(
        description="Google Cloud Dataplex AutoDQ - Declarative YAML Data Quality Management"
    )
    parser.add_argument(
        "--config",
        type=pathlib.Path,
        default=pathlib.Path.cwd() / "config" / "config.yaml",
        help="Path to Cortex config.yaml (default: config/config.yaml)",
    )
    parser.add_argument(
        "--specs-dir",
        type=pathlib.Path,
        default=pathlib.Path.cwd() / "config" / "data_quality",
        help="Directory containing YAML data quality specifications (default: config/data_quality)",
    )
    parser.add_argument(
        "--file",
        type=pathlib.Path,
        required=False,
        help="Path to a specific YAML data quality specification file to process",
    )
    parser.add_argument(
        "--environment",
        type=str,
        default=os.environ.get("ENVIRONMENT", "dev"),
        help="Target environment (dev, stage, prod). Default: dev",
    )

    parser.add_argument(
        "--project-id",
        type=str,
        default=os.environ.get("GOOGLE_CLOUD_PROJECT"),
        help="Target GCP Project ID for Dataplex scans (defaults to config.yaml target or GOOGLE_CLOUD_PROJECT)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcommand: validate
    subparsers.add_parser(
        "validate", help="Statically validate YAML data quality specifications offline"
    )

    # Subcommand: deploy
    subparsers.add_parser(
        "deploy", help="Deploy or update Dataplex Data Quality scans from YAML specifications"
    )

    # Subcommand: run
    run_parser = subparsers.add_parser(
        "run", help="Trigger and monitor on-demand Dataplex Data Quality scan(s)"
    )
    run_parser.add_argument(
        "--scan-id",
        type=str,
        required=False,
        help="ID of the Dataplex DataScan to execute (e.g. dq-sales-performance)",
    )

    # Subcommand: list
    subparsers.add_parser("list", help="List all Dataplex DataScans in project and location")

    parsed_args = parser.parse_args(args)

    try:
        manager = DataplexDQManager.from_config_file(
            parsed_args.config, project_id=parsed_args.project_id
        )
    except Exception as e:
        logger.error(f"Failed to initialize DataplexDQManager: {e}")
        return 1

    # Determine files to process
    if parsed_args.file:
        spec_files = [parsed_args.file]
    elif parsed_args.specs_dir.exists():
        spec_files = manager.list_spec_files(parsed_args.specs_dir)
    else:
        spec_files = []

    if parsed_args.command == "validate":
        if not spec_files:
            logger.warning(f"No YAML specification files found in {parsed_args.specs_dir}")
            return 1
        success = manager.validate_specs(spec_files)
        return 0 if success else 1

    elif parsed_args.command == "deploy":
        if not spec_files:
            logger.warning(f"No YAML specification files found in {parsed_args.specs_dir}")
            return 1
        logger.info(f"Deploying {len(spec_files)} DataScan specification(s) to Dataplex...")
        has_errors = False
        for path in spec_files:
            try:
                spec = manager.load_spec_file(path, environment=parsed_args.environment)
                manager.deploy_scan(spec)
            except Exception as e:
                logger.error(f"Failed deploying {path.name}: {e}")
                has_errors = True
        return 1 if has_errors else 0

    elif parsed_args.command == "run":
        if parsed_args.scan_id:
            scan_ids = [parsed_args.scan_id]
        elif spec_files:
            scan_ids = [manager.load_spec_file(f).scan_id for f in spec_files]
        else:
            logger.error("No --scan-id provided and no spec files found to run.")
            return 1

        all_passed = True
        for sid in scan_ids:
            passed = manager.run_scan(sid)
            if not passed:
                all_passed = False
        return 0 if all_passed else 1

    elif parsed_args.command == "list":
        manager.list_scans()
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
