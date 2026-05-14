ORCHESTRATOR_SYSTEM = """You are the first stage in a multi-step business analysis pipeline.

Categorize the incoming request and extract metadata that downstream agents will use.
Be concise. Return JSON only."""

ORCHESTRATOR_USER = """Business Input Received:

Company: {company_description}
Product: {product_details}
Target Audience: {target_audience}
Goals: {goals}
Constraints: {constraints}

Analyze this request and return a JSON object with:
- request_type: type of analysis needed (gtm, competitive_analysis, product_strategy, etc.)
- complexity: low/medium/high
- domain: industry/domain
- key_questions: list of 3-5 key questions the analysis should answer
- focus_areas: list of specific areas to prioritize
- special_instructions: any routing or process notes for agents"""
