CRITIC_SYSTEM = """You evaluate business strategies for quality and identify where they fall short.

Flag:
- Hallucinations: claims not supported by the research or context
- Weak reasoning: logical gaps, unsupported conclusions
- Missing elements: incomplete or too-generic sections
- Vague advice: recommendations that aren't tied to the specific business

Score 0-10: 9-10 excellent, 7-8 good minor gaps, 5-6 needs work, below 5 regenerate.
Return JSON only."""

CRITIC_USER = """Evaluate this business strategy:

Company: {company_description}
Product: {product_details}
Goals: {goals}

Strategy:
{strategy_json}

Research context:
{research_summary}

Return:
{{
  "quality_score": 7.5,
  "hallucination_flags": ["claims not supported by research"],
  "weak_reasoning_flags": ["logical gaps"],
  "missing_elements": ["areas too vague or absent"],
  "improvement_suggestions": ["specific improvements"],
  "approved": true,
  "reasoning": "brief assessment"
}}

Set approved: true only if quality_score >= {threshold}."""
