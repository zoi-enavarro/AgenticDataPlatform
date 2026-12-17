from mcp.server.fastmcp import FastMCP
from docxtpl import DocxTemplate
import os

def setup_test():
    try:
        from docx import Document
        # Just create a basic docx without docxtpl to use as a template
        doc = Document()
        doc.add_heading('Maintenance Report', 0)
        doc.add_paragraph('Employee: {{ name }}')
        doc.add_paragraph('Date: {{ date }}')
        doc.add_paragraph('Findings: {{ findings }}')
        
        template_path = os.path.abspath("test_template.docx")
        doc.save(template_path)
        print(f"Created template at {template_path}")
        return template_path
    except ImportError:
        print("Please run `uv pip install python-docx docxtpl` to run this test.")
        return None

if __name__ == "__main__":
    template_path = setup_test()
    if template_path:
        # Test filling it out
        from docx_templater_mcp.server import fill_docx
        output_path = os.path.abspath("test_output.docx")
        data = {
            "name": "Philip Beyer",
            "date": "2026-04-16",
            "findings": "All systems operational. Replaced one sensor."
        }
        print("Running fill_docx...")
        result = fill_docx(template_path, output_path, data)
        print(result)
