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

import pathlib
from unittest.mock import MagicMock

from google.api_core import exceptions
from google.cloud import dataplex_v1

from tools.data_quality import DataplexDQManager


def test_load_spec_and_build_rules(tmp_path):
    spec_yaml = """
scan_id: test-scan
display_name: "Test Scan"
target:
  project_id: "test-proj"
  dataset_id: "mart"
  table_id: "test_table"
rules:
  - name: "rule-nn"
    dimension: COMPLETENESS
    column: "col1"
    type: non_null
  - name: "rule-range"
    dimension: VALIDITY
    column: "col2"
    type: range
    min_value: "10"
    max_value: "100"
    strict_min: true
    strict_max: false
  - name: "rule-set"
    dimension: VALIDITY
    column: "status"
    type: set
    values: ["A", "B"]
  - name: "rule-unique"
    dimension: UNIQUENESS
    column: "id"
    type: uniqueness
  - name: "rule-row"
    dimension: VALIDITY
    type: row_condition
    sql_expression: "col1 > 0"
"""
    spec_file = tmp_path / "test_spec.yaml"
    spec_file.write_text(spec_yaml)

    manager = DataplexDQManager(project_id="test-proj", location="europe-west3")
    spec = manager.load_spec_file(spec_file)

    assert spec.scan_id == "test-scan"
    expected_target = "//bigquery.googleapis.com/projects/test-proj/datasets/mart/tables/test_table"
    assert spec.target_resource == expected_target

    rules = spec.build_dataplex_rules()
    assert len(rules) == 5

    scan = spec.build_datascan()
    assert scan.data.resource == spec.target_resource
    assert scan.type_ == dataplex_v1.DataScanType.DATA_QUALITY
    assert len(scan.data_quality_spec.rules) == 5
    assert scan.data_quality_spec.catalog_publishing_enabled is True


def test_validation_of_live_specs():
    project_root = pathlib.Path(__file__).resolve().parent.parent.parent
    specs_dir = project_root / "config" / "data_quality"
    assert specs_dir.exists(), f"Specs directory {specs_dir} does not exist"

    manager = DataplexDQManager(project_id="ssg-prj-data-dev", location="europe-west3")
    specs = manager.list_spec_files(specs_dir)
    assert len(specs) >= 2

    success = manager.validate_specs(specs)
    assert success is True


def test_deploy_scan_creates_when_not_found(tmp_path):
    spec_yaml = """
scan_id: new-scan
target:
  dataset_id: "mart"
  table_id: "new_table"
rules:
  - name: "nn"
    column: "id"
    type: non_null
"""
    spec_file = tmp_path / "new_spec.yaml"
    spec_file.write_text(spec_yaml)

    manager = DataplexDQManager(project_id="test-proj", location="europe-west3")
    spec = manager.load_spec_file(spec_file)

    mock_client = MagicMock()
    mock_client.get_data_scan.side_effect = exceptions.NotFound("Scan not found")
    mock_op = MagicMock()
    mock_result = MagicMock()
    mock_result.name = "projects/test-proj/locations/europe-west3/dataScans/new-scan"
    mock_op.result.return_value = mock_result
    mock_client.create_data_scan.return_value = mock_op

    manager._client = mock_client
    deployed_name = manager.deploy_scan(spec)

    assert deployed_name == "projects/test-proj/locations/europe-west3/dataScans/new-scan"
    mock_client.create_data_scan.assert_called_once()
