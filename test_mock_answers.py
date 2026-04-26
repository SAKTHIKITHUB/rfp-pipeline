#!/usr/bin/env python3
"""
Test script for mock answer generation -- does NOT load heavy ML models.
Validates that the mock answer system produces contextual responses.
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
    elif any(word in q_lower for word in ["staff", "team", "personnel", "resource", "retention"]):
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
            f"Based on the provided documentation: {context_summary} This capability is "
            f"fully supported through our comprehensive service offerings and "
            f"organizational infrastructure."
        )


def test_mock_answers():
    """Test mock answer generation with sample questions and local chunks."""

    # Load questions
    questions_file = PROJECT_ROOT / "data" / "questions.txt"
    if not questions_file.exists():
        print(f"Questions file not found at {questions_file}")
        return

    with open(questions_file, "r", encoding="utf-8") as f:
        questions = [line.strip() for line in f if line.strip()]

    # Load local chunks for context
    chunks_file = PROJECT_ROOT / "parsed" / "local_chunks.json"
    if chunks_file.exists():
        with open(chunks_file, "r", encoding="utf-8") as f:
            chunks = json.load(f)
        print(f"Loaded {len(questions)} questions and {len(chunks)} document chunks\n")
        context = "\n".join(chunks[:5])
    else:
        print(f"Chunks file not found at {chunks_file} -- using empty context")
        chunks = []
        context = ""

    print("=" * 80)
    print("MOCK Q&A OUTPUT")
    print("=" * 80)

    for i, question in enumerate(questions, 1):
        answer = generate_mock_answer(question, context)
        print(f"\nQuestion {i}:")
        print(question)
        print(f"\nAnswer:")
        print(answer)
        print("-" * 80)


if __name__ == "__main__":
    test_mock_answers()
