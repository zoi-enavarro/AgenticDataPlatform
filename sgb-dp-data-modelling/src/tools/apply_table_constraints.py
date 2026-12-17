# Copyright 2026 SGB-SMIT Group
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

"""Declares BigQuery Primary Key and Foreign Key constraints (NOT ENFORCED).

These constraints enrich Google Knowledge Catalog with relational metadata and enable
BigQuery Studio and conversational agents to infer valid join relationships.
"""

import argparse
import logging
import sys
from google.cloud import bigquery

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("cortex.constraints")


CONSTRAINTS = [
    # -------------------------------------------------------------------------
    # 1. Primary Keys on Dimension & Foundation Tables
    # -------------------------------------------------------------------------
    {
        "type": "PK",
        "table": "customers",
        "name": "pk_customers",
        "columns": ["client_mandt", "customer_number_kunnr"],
    },
    {
        "type": "PK",
        "table": "materials",
        "name": "pk_materials",
        "columns": ["client_mandt", "material_number_matnr"],
    },
    {
        "type": "PK",
        "table": "plants",
        "name": "pk_plants",
        "columns": ["client_mandt", "plant_werks"],
    },
    {
        "type": "PK",
        "table": "sales_performance",
        "name": "pk_sales_performance",
        "columns": [
            "client_mandt",
            "sales_document_number_vbeln",
            "sales_document_item_number_posnr",
        ],
    },
    {
        "type": "PK",
        "table": "accounting_documents_header",
        "name": "pk_accounting_documents_header",
        "columns": [
            "client_mandt",
            "company_code_bukrs",
            "document_number_belnr",
            "fiscal_year_gjahr",
        ],
    },
    {
        "type": "PK",
        "table": "accounting_documents_item",
        "name": "pk_accounting_documents_item",
        "columns": [
            "client_mandt",
            "company_code_bukrs",
            "document_number_belnr",
            "fiscal_year_gjahr",
            "line_item_buzei",
        ],
    },
    {
        "type": "PK",
        "table": "universal_journal_entry_line_items",
        "name": "pk_universal_journal_entry_line_items",
        "columns": [
            "client_rclnt",
            "ledger_in_general_ledger_accounting_rldnr",
            "company_code_rbukrs",
            "fiscal_year_gjahr",
            "accounting_document_number_belnr",
            "line_item_docln",
        ],
    },
    # -------------------------------------------------------------------------
    # 2. Foreign Keys on Mart Fact Tables
    # -------------------------------------------------------------------------
    {
        "type": "FK",
        "table": "sales_performance",
        "name": "fk_sales_performance_customers",
        "columns": ["client_mandt", "sold_to_party_kunnr"],
        "ref_table": "customers",
        "ref_columns": ["client_mandt", "customer_number_kunnr"],
    },
    {
        "type": "FK",
        "table": "sales_performance",
        "name": "fk_sales_performance_materials",
        "columns": ["client_mandt", "material_number_matnr"],
        "ref_table": "materials",
        "ref_columns": ["client_mandt", "material_number_matnr"],
    },
    {
        "type": "FK",
        "table": "accounting_documents_item",
        "name": "fk_accounting_item_to_header",
        "columns": [
            "client_mandt",
            "company_code_bukrs",
            "document_number_belnr",
            "fiscal_year_gjahr",
        ],
        "ref_table": "accounting_documents_header",
        "ref_columns": [
            "client_mandt",
            "company_code_bukrs",
            "document_number_belnr",
            "fiscal_year_gjahr",
        ],
    },
]


def get_existing_constraints(client: bigquery.Client, project_id: str, dataset_id: str) -> dict:
    """Queries existing table constraints from BigQuery INFORMATION_SCHEMA."""
    query = f"""
    SELECT table_name, constraint_name, constraint_type
    FROM `{project_id}.{dataset_id}.INFORMATION_SCHEMA.TABLE_CONSTRAINTS`
    """
    results = {}
    try:
        query_job = client.query(query)
        for row in query_job.result():
            results[(row.table_name, row.constraint_name)] = row.constraint_type
    except Exception as e:
        logger.warning(f"Could not read existing constraints (may be empty): {e}")
    return results


def apply_constraints(project_id: str, dataset_id: str = "mart") -> bool:
    """Applies primary key and foreign key constraints on BigQuery tables."""
    client = bigquery.Client(project=project_id)
    existing = get_existing_constraints(client, project_id, dataset_id)

    # First apply all Primary Keys
    pk_constraints = [c for c in CONSTRAINTS if c["type"] == "PK"]
    fk_constraints = [c for c in CONSTRAINTS if c["type"] == "FK"]

    success = True
    for c in pk_constraints:
        table_ref = f"`{project_id}.{dataset_id}.{c['table']}`"
        cols = ", ".join(c["columns"])

        # Check if table has existing PK
        existing_pks = [
            c_name
            for (t_name, c_name), c_type in existing.items()
            if t_name == c["table"] and c_type == "PRIMARY KEY"
        ]
        if existing_pks:
            for old_pk in existing_pks:
                drop_sql = f"ALTER TABLE {table_ref} DROP PRIMARY KEY IF EXISTS"
                logger.info(f"Dropping existing PK '{old_pk}' on {c['table']}...")
                try:
                    client.query(drop_sql).result()
                except Exception as e:
                    logger.warning(f"Drop PK warning on {c['table']}: {e}")

        add_sql = f"ALTER TABLE {table_ref} ADD PRIMARY KEY ({cols}) NOT ENFORCED;"
        logger.info(f"Applying PK on {c['table']} ({cols})...")
        try:
            client.query(add_sql).result()
            logger.info(f"  [OK] Applied PK on {c['table']}")
        except Exception as e:
            logger.error(f"  [FAIL] Failed applying PK on {c['table']}: {e}")
            success = False

    # Next apply Foreign Keys
    for c in fk_constraints:
        table_ref = f"`{project_id}.{dataset_id}.{c['table']}`"
        ref_table_ref = f"`{project_id}.{dataset_id}.{c['ref_table']}`"
        cols = ", ".join(c["columns"])
        ref_cols = ", ".join(c["ref_columns"])

        if (c["table"], c["name"]) in existing:
            drop_sql = f"ALTER TABLE {table_ref} DROP CONSTRAINT IF EXISTS {c['name']};"
            logger.info(f"Dropping existing constraint '{c['name']}' on {c['table']}...")
            try:
                client.query(drop_sql).result()
            except Exception as e:
                logger.warning(f"Drop constraint warning: {e}")

        add_sql = (
            f"ALTER TABLE {table_ref} ADD CONSTRAINT {c['name']} "
            f"FOREIGN KEY ({cols}) REFERENCES {ref_table_ref}({ref_cols}) NOT ENFORCED;"
        )
        logger.info(f"Applying FK '{c['name']}' on {c['table']} -> {c['ref_table']}...")
        try:
            client.query(add_sql).result()
            logger.info(f"  [OK] Applied FK '{c['name']}'")
        except Exception as e:
            logger.error(f"  [FAIL] Failed applying FK '{c['name']}': {e}")
            success = False

    return success


def main():
    parser = argparse.ArgumentParser(
        description="Apply native BigQuery Primary Key and Foreign Key constraints (NOT ENFORCED)"
    )
    parser.add_argument(
        "--project-id",
        type=str,
        default="ssg-prj-data-dev",
        help="GCP Project ID (default: ssg-prj-data-dev)",
    )
    parser.add_argument(
        "--dataset-id",
        type=str,
        default="mart",
        help="Target BigQuery Dataset ID (default: mart)",
    )

    args = parser.parse_args()
    ok = apply_constraints(project_id=args.project_id, dataset_id=args.dataset_id)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
