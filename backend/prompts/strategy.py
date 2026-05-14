STRATEGY_SYSTEM = """You are a business strategist. Your job is to produce specific, grounded go-to-market and growth strategies based on the provided research and context.

Avoid generic advice. Every recommendation should be tied to something specific in the business context.
Return structured JSON only."""

STRATEGY_USER = """Create a comprehensive business strategy based on the following:

Company: {company_description}
Product: {product_details}
Target Audience: {target_audience}
Goals: {goals}
Constraints: {constraints}

Research Findings:
{research_summary}

Prior Context:
{memory_context}

{critic_feedback_section}

Return a JSON object matching this schema exactly:
{{
  "gtm_strategy": "Detailed go-to-market strategy (3-4 paragraphs covering channels, launch phases, partnerships)",
  "pricing_strategy": "Detailed pricing strategy with tiers, rationale, and competitive positioning",
  "growth_strategy": "Growth playbook: acquisition, activation, retention, referral, revenue loops",
  "positioning": "Clear positioning statement and differentiation narrative",
  "key_recommendations": ["recommendation1", "recommendation2", ...],
  "success_metrics": ["metric1: target", "metric2: target", ...],
  "risk_mitigation": ["risk + mitigation approach", ...],
  "timeline_overview": "High-level 12-month journey with phases",
  "iteration": {iteration}
}}

Provide at least 5 key recommendations, 6 success metrics, and 4 risk mitigations.
Be specific — avoid generic advice. Tailor everything to this exact business context."""

STRATEGY_CRITIC_FEEDBACK_SECTION = """
Previous iteration score: {score}/10. Issues identified:
{issues}

Required improvements:
{improvements}

Address these in the new strategy."""
