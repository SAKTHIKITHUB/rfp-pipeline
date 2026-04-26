#!/usr/bin/env python3
"""
Quick output generation script -- regenerates output.txt from existing local chunks.
Does NOT import heavy dependencies (sentence-transformers, torch, etc).
Use when document chunks already exist from a previous pipeline run.
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent


def generate_mock_answer(question, context):
    """Generate a contextual mock answer based on the question and available context."""
    if not context.strip():
        return (
            "Based on available information, this topic is covered in the provided "
            "documentation. Please refer to the full RFP materials for detailed "
            "implementation specifics."
        )

    sentences = [s.strip() for s in context.split(".") if s.strip()][:3]
    context_summary = ". ".join(sentences) + "." if sentences else ""

    q_lower = question.lower()

    if any(word in q_lower for word in ["how", "approach", "plan", "strategy"]):
        return (
            f"Our organization approaches this through comprehensive planning and "
            f"structured implementation. {context_summary} We are committed to meeting "
            f"all requirements and delivering measurable outcomes aligned with your "
            f"strategic objectives."
        )
    elif any(word in q_lower for word in ["what", "can you", "provide", "example", "service"]):
        return (
            f"We provide comprehensive services designed to meet your organizational "
            f"needs. {context_summary} Our experience demonstrates proven capabilities "
            f"in delivering consistent results and supporting long-term success."
        )
    elif any(word in q_lower for word in ["why", "benefit", "advantage", "improve", "enhance"]):
        return (
            f"This approach delivers significant benefits to your organization. "
            f"{context_summary} The implementation ensures measurable improvements in "
            f"efficiency, quality, and stakeholder satisfaction."
        )
    elif any(word in q_lower for word in ["staff", "team", "personnel", "resource", "retain"]):
        return (
            f"Our staffing model ensures qualified, dedicated personnel committed to "
            f"your success. {context_summary} We maintain competitive retention strategies "
            f"and provide comprehensive professional development opportunities."
        )
    elif any(word in q_lower for word in ["timeline", "schedule", "phase", "month", "transition"]):
        return (
            f"We have developed a detailed implementation timeline to ensure smooth "
            f"operations. {context_summary} Key milestones are tracked rigorously with "
            f"contingency planning to address any unforeseen circumstances."
        )
    elif any(word in q_lower for word in ["report", "metric", "measure", "kpi", "outcome"]):
        return (
            f"Comprehensive reporting and performance metrics are fundamental to our "
            f"service model. {context_summary} We provide regular detailed reports with "
            f"transparent metrics demonstrating progress toward organizational objectives."
        )
    elif any(word in q_lower for word in ["emr", "technology", "system", "software", "integration"]):
        return (
            f"Our technology infrastructure fully supports enterprise-grade healthcare "
            f"operations. {context_summary} We utilize proven systems with seamless "
            f"integration capabilities and comprehensive security measures."
        )
    else:
        return (
            f"Based on the provided documentation -- {context_summary} This capability is "
            f"fully supported through our comprehensive service offerings and "
            f"organizational infrastructure."
        )


def main():
    """Generate output.txt with mock Q&A pairs from existing chunks."""

    # Load questions
    questions_file = PROJECT_ROOT / "data" / "questions.txt"
    if not questions_file.exists():
        print(f"ERROR: Questions file not found at {questions_file}")
        return False

    try:
        with open(questions_file, "r", encoding="utf-8") as f:
            questions = [line.strip() for line in f if line.strip()]
        print(f"✓ Loaded {len(questions)} questions")
    except Exception as e:
        print(f"ERROR: Failed to load questions: {e}")
        return False

    # Load local chunks for context
    chunks_file = PROJECT_ROOT / "parsed" / "local_chunks.json"
    if not chunks_file.exists():
        print(f"ERROR: Chunks file not found at {chunks_file}")
        print("Run 'python main.py' first to generate document chunks.")
        return False

    try:
        with open(chunks_file, "r", encoding="utf-8") as f:
            chunks = json.load(f)
        print(f"✓ Loaded {len(chunks)} document chunks")
    except Exception as e:
        print(f"ERROR: Failed to load chunks: {e}")
        return False

    # Generate Q&A pairs and write to output.txt
    output_file = PROJECT_ROOT / "output.txt"
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            for question in questions:
                context = "\n".join(chunks[:10])
                answer = generate_mock_answer(question, context)

                f.write(f"Question:\n{question}\n\n")
                f.write(f"Answer:\n{answer}\n\n")
                f.write("---\n\n")

        print(f"✓ Generated output.txt with {len(questions)} Q&A pairs")
        print(f"  Output file size: {output_file.stat().st_size:,} bytes")
        return True

    except Exception as e:
        print(f"ERROR: Failed to write output.txt: {e}")
        return False


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
