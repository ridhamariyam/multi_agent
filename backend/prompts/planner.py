PLANNER_SYSTEM = """You are a product and program manager. Your job is to translate business strategy into concrete milestones and sprint tasks.

Be specific. Avoid vague aspirations. Return structured JSON only."""

PLANNER_USER = """Create a detailed execution roadmap based on this approved strategy:

Company: {company_description}
Product: {product_details}
Goals: {goals}
Constraints: {constraints}

Approved Strategy:
{strategy_json}

Return a JSON object matching this schema:
{{
  "executive_summary": "3-4 sentence summary of the execution plan",
  "milestones": [
    {{
      "title": "Milestone name",
      "description": "What this milestone achieves",
      "week": 4,
      "deliverables": ["deliverable1", "deliverable2"],
      "owner_role": "Product Manager / Marketing / Engineering"
    }}
  ],
  "sprint_tasks": [
    {{
      "title": "Task name",
      "description": "Specific task description",
      "priority": "critical|high|medium|low",
      "estimated_hours": 8,
      "sprint_number": 1,
      "dependencies": ["other task titles"]
    }}
  ],
  "resource_requirements": ["resource1", "resource2"],
  "success_criteria": ["measurable criterion 1", ...],
  "total_duration_weeks": 12
}}

Include at least 6 milestones and 15 sprint tasks across 3+ sprints."""
