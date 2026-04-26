"""
Utility to save parsed PDF text to a single consolidated text file.
"""

from pathlib import Path


def append_parsed_text(docs: list, pdf_filename: str, output_file: str = None):
    """
    Append extracted text from parsed documents to a consolidated text file.

    Args:
        docs: List of Document objects with .page_content attribute.
        pdf_filename: Name of the source PDF file (for labeling in output).
        output_file: Path to the output text file. Defaults to all_parsed_output.txt
                     in the project root.
    """
    if output_file is None:
        output_file = Path(__file__).parent.parent / "all_parsed_output.txt"

    output_file = Path(output_file)

    try:
        with open(output_file, "a", encoding="utf-8") as f:
            f.write(f"\n{'=' * 80}\n")
            f.write(f"SOURCE: {pdf_filename}\n")
            f.write(f"{'=' * 80}\n\n")

            for doc in docs:
                content = getattr(doc, "page_content", str(doc))
                if content and content.strip():
                    f.write(content)
                    f.write("\n\n")

        print(f"[SaveText] [OK] Appended text from '{pdf_filename}' to {output_file.name}")

    except Exception as e:
        print(f"[SaveText] [FAIL] Failed to write text: {e}")
