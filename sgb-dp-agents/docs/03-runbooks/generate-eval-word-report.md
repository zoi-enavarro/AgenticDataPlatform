---
title: "Generate eval word report"
type: runbook
status: active
owner_role: "Quality engineer"
skill: ".agents/skills/eval-report/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Generate eval word report

## 1. Outcome

A formal, executive-ready Word document (`.docx`) summarizing empirical quality evaluation scores, benchmark metric distributions, pass/fail breakdowns, and low-scoring error analyses is generated in SGB-SMIT corporate branding (`#004772` Navy, `#00A4B3` Teal).

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_contract_agent` | Directory name under `agents/` |
| `eval_results.json` | Evaluation output file | `agents/<agent_name>/tests/eval/eval_results.json` |
| `.eval-pass.json` | Evaluation pass stamp | `agents/<agent_name>/.eval-pass.json` |

Required access: Local read access to evaluation result files; `python-docx` and `pyyaml` installed in virtual environment.

## 3. Steps

1. Verify that evaluation results are present:

   ```bash
   test -f "agents/<agent_name>/tests/eval/eval_results.json"
   ```

   Expected result: Command exits with status 0.

2. Generate the Word evaluation summary report:

   ```bash
   uv run python tasks.py eval-report <agent_name>
   ```

   Expected result: Script executes, parses evaluation results, formats the Word report with corporate styling, and prints the output path.

3. Verify output file generation:

   ```bash
   ls -la agents/<agent_name>/docs/eval-reports/*.docx
   ```

   Expected result: Word document exists with non-zero file size.

## 4. Verification

- Inspect Word document integrity and metadata:

  ```bash
  python3 -c "
  import glob, docx
  files = sorted(glob.glob('agents/<agent_name>/docs/eval-reports/*.docx'))
  assert files, 'No report found'
  doc = docx.Document(files[-1])
  print('Total paragraphs:', len(doc.paragraphs))
  print('Total tables:', len(doc.tables))
  assert len(doc.paragraphs) > 5, 'Report is empty'
  print('Report verification successful:', files[-1])
  "
  ```

## 5. Rollback

1. In case of corrupt or outdated report generation:
   - Delete stale report: `rm -f agents/<agent_name>/docs/eval-reports/*.docx`.
   - Re-run evaluation suite: `uv run python tasks.py eval <agent_name>`.
   - Re-generate report.

## 6. Used by

- Playbooks: [Evaluation regression triage and resolution](../04-playbooks/eval-regression-triage.md)
- Architecture: [Declarative agent lifecycle](../01-agent-architecture/declarative-lifecycle.md)
