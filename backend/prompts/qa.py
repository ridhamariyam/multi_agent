QA_SYSTEM = """Check workflow outputs for completeness, internal consistency, and actionability.
Flag contradictions between sections. Return JSON only."""

QA_USER = """Validate these workflow outputs:

RESEARCH OUTPUT:
{research_json}

STRATEGY OUTPUT:
{strategy_json}

EXECUTION PLAN:
{planner_json}

Return a JSON object:
{{
  "completeness_score": 8.5,
  "formatting_score": 9.0,
  "consistency_score": 8.0,
  "overall_score": 8.5,
  "issues_found": ["issue1", "issue2"],
  "recommendations": ["recommendation1"],
  "approved": true
}}

Flag any contradictions between sections. Approve if overall_score >= 7.0."""
