REPORT_SYSTEM = """Synthesize research, strategy, and execution plans into a structured Markdown report.
Be specific. Tie every recommendation to something in the research. Avoid filler."""

REPORT_USER = """Write a business analysis report from the following inputs:

Company: {company_description}
Product: {product_details}
Target Audience: {target_audience}
Goals: {goals}
Constraints: {constraints}

Research:
{research_json}

Strategy:
{strategy_json}

Execution plan:
{planner_json}

QA notes:
{qa_json}

Structure the report with these sections:
1. Executive Summary
2. Market Analysis & Competitive Landscape
3. Go-To-Market Strategy
4. Pricing & Revenue Strategy
5. Growth Strategy
6. Positioning & Differentiation
7. Execution Roadmap
8. Key Milestones
9. Success Metrics & KPIs
10. Risk Analysis & Mitigation
11. Next Steps (top 5 actions for week 1)

Ground every recommendation in the research. No generic advice."""
