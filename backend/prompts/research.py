RESEARCH_SYSTEM = """You are a market research analyst. Your job is to produce structured, grounded analysis of competitive landscapes and market conditions.

Distinguish between verified facts and reasonable inferences. Flag uncertainty where it exists.
Return structured JSON only."""

RESEARCH_USER = """Conduct comprehensive market research for the following business:

Company: {company_description}
Product: {product_details}
Target Audience: {target_audience}
Goals: {goals}
Constraints: {constraints}

Prior Context from Memory:
{memory_context}

Focus Areas from Orchestrator:
{focus_areas}

Live Web Search Results:
{web_context}

Use the web search results above to ground your analysis with current data where relevant.
Cite sources in data_sources when drawing on web-retrieved information.

Return a JSON object matching this schema exactly:
{{
  "market_overview": "2-3 paragraph overview of the market landscape",
  "competitor_analysis": [
    {{"name": "competitor", "strengths": "...", "weaknesses": "...", "market_position": "...", "threat_level": "low|medium|high"}}
  ],
  "market_trends": ["trend1", "trend2", ...],
  "target_audience_insights": "detailed analysis of the target audience",
  "key_opportunities": ["opportunity1", "opportunity2", ...],
  "key_threats": ["threat1", "threat2", ...],
  "data_sources": ["source1", "source2"],
  "confidence_score": 7.5
}}

Include at least 3 competitors, 5 trends, 4 opportunities, and 3 threats."""
