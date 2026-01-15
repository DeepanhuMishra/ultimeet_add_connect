import os
import json
import re
from typing import List, Dict, Any, Optional
from openai import OpenAI
from src.utils.logger_utils import get_logger
from datetime import datetime

logger = get_logger(__name__)

class DateTimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

class LLMService:
    def __init__(self):
        self.api_key = os.environ.get("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")
        self.client = OpenAI(api_key=self.api_key)
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    def extract_json(self, text: str) -> Dict[str, Any]:
        if not text:
            raise ValueError("Empty LLM output")
        # Find the first { and the last }
        text = text.strip()
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            json_str = text[start:end+1]
            try:
                return json.loads(json_str)
            except json.JSONDecodeError:
                # Try more aggressive cleanup
                json_str = re.sub(r"//.*", "", json_str) # remove comments
                return json.loads(json_str)
        raise ValueError(f"No JSON found in LLM response: {text[:100]}...")

    def route_projects(self, batch_data: List[Dict[str, Any]], existing_summaries: List[Dict[str, Any]]) -> List[str]:
        prompt = f"""
You are an organizational intelligence *routing* system.

You receive:
1. A batch of emails/communications.
2. Existing project list with summaries, people, mail_ids, and progress_logs.

Your task:
- Decide which existing projects' FULL details are needed from MongoDB to
  correctly understand and update the work represented in these communications.
- If no existing projects seem relevant, return an empty array for projects.

Return STRICT JSON ONLY exactly in this format:

{{
  "projects": [
    "Project A",
    "Project B"
  ]
}}

Rules:
- "projects" MUST be an array of strings.
- Each string MUST be a project_name taken from the Existing Projects Summary.
- If no existing projects seem relevant, return:
  {{ "projects": [] }}
- Do NOT include any explanation or extra keys, JSON only.

Existing Projects Summary:
{json.dumps(existing_summaries, indent=2, cls=DateTimeEncoder)}

Batch Communications:
{json.dumps(batch_data, indent=2, cls=DateTimeEncoder)}
"""
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        content = resp.choices[0].message.content
        projects = self.extract_json(content).get("projects", [])
        logger.info(f"LLM routed to projects: {projects}")
        return projects

    def analyze_batch(self, batch_data: List[Dict[str, Any]], existing_projects: List[Dict[str, Any]]) -> Dict[str, Any]:
        prompt = f"""
You are an organizational intelligence system.

You receive:
1. A batch of communications.
2. Existing project details (full documents) with summaries, people, mail_ids, and progress_logs.

Your tasks:
- Any communication related to organization/work/projects/teams/tasks/meetings/issues/decisions/planning MUST belong to a project (new or existing).
- Ignore only promotional/newsletter/spam/discount/personal junk.
-
- For communications that clearly do not fit any existing project, you MUST create
  appropriate new projects in the "new_projects" array with the structure below.

Existing Projects (full details):
{json.dumps(existing_projects, indent=2, cls=DateTimeEncoder)}

Batch Communications:
{json.dumps(batch_data, indent=2, cls=DateTimeEncoder)}

Return STRICT JSON ONLY exactly in this format:

{{
  "updated_existing_projects": [
    {{
      "project_id": "",
      "project_name": "",
      "project_type": "",
      "updated_summary": "",
      "updated_people": [],
      "updated_mail_ids": [],
      "new_progress_logs": []
    }}
  ],
  "new_projects": [
    {{
      "project_name": "",
      "project_type": "",
      "summary": "",
      "people_involved": [],
      "mail_ids": [],
      "project_progress": []
    }}
  ],
  "ignored_mails": []
}}

Rules:
- mail_ids (or communication ids) MUST match input id fields EXACTLY.
- Progress logs must be specific, factual, include names + dates if present.
- Every non-ignored, work-related communication MUST either:
  - be linked to one of the existing projects (in updated_existing_projects), OR
  - cause creation/extension of a suitable new project in "new_projects".
- project_type will be either "sales", "marketing", "engineering", "product", "design", "operations", "finance", "hr", "legal", "customer support", "other".
- No explanation, no extra text, JSON only.
"""
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        content = resp.choices[0].message.content
        return self.extract_json(content)
