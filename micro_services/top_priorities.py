from pymongo import MongoClient
import os
import dotenv
from openai import OpenAI
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
tasks_col = db["tasks"]
top_tasks = db["priority_tasks"]


def redefine_priorities(tasks, current_top_tasks):
    prompt = f"""You are a decision-support system for project management.

You will be given a list of tasks in JSON format (all the tasks of the user) and a list of top 5 tasks (the current top priority tasks).
Each task contains:
- task_id
- task_description
- project_id
- status
- employee_priority

Your job is to:
1. Classify tasks into the categories listed below
2. Rewrite the task_description into an urgent, action-oriented statement
3. If no task from the tasks list fits a category better than the current top task in that category, retain the current top task.

Categories:

1. at_risk  
   Tasks that indicate delays, blockers, uncertainty, or delivery risk.

2. pipeline_integrity  
   Tasks affecting data correctness, system reliability, architecture, or process stability.

3. execution_confidence  
   Tasks that improve clarity, onboarding, preparedness, or team readiness.

4. sales_process_decision  
   Tasks related to customers, demos, onboarding, sales enablement, or external delivery.

5. execution_ownership_decision  
   Tasks that clarify responsibility, ownership, accountability, or delegation.

Urgency rewriting rules:
- Rewrite task_description to clearly express urgency or pending action.
- Use second-person language when appropriate (e.g., "You need to", "You are yet to", "Action required").
- Do NOT add new facts, dates, or assumptions.
- Preserve the original meaning.
- Do NOT change any other task fields.

Classification rules:
- Select at most one task per category.
- If no task applies, and there is no task in current priorities then return:
  "Everything is good in this category."
- Do NOT invent tasks.
- A task may appear in more than one category if clearly applicable.
- Output must be valid JSON only.
- Do not include explanations or extra text.

Input tasks:
{tasks}

Current Top Tasks:
{current_top_tasks}

Return output in the following structure:

{{
  "at_risk": <task_object_or_message>,
  "pipeline_integrity": <task_object_or_message>,
  "execution_confidence": <task_object_or_message>,
  "sales_process_decision": <task_object_or_message>,
  "execution_ownership_decision": <task_object_or_message>
}}
"""

    # Example (pseudo-code)
    llm_client = OpenAI(api_key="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")
    response = llm_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )

    return (response.choices[0].message.content).replace("json","").replace("```","")

def toppriorities(user_id, logger):
    try:
        current_top_tasks_ids = list(top_tasks.find({"user_id": user_id}, {"_id": 0, "user_id": 0}))
        current_top_tasks = {}
        categories = ["at_risk", "pipeline_integrity", "execution_confidence", "sales_process_decision", "execution_ownership_decision"]
        print("Top - ", current_top_tasks_ids)
        for tsk in range(5):
            to_append=(tasks_col.find_one({"task_id": current_top_tasks_ids[0][categories[tsk]]}, {"_id": 0, "task_id": 1, "task_description": 1, "project_id": 1, "status": 1, "assignee": 1, "employee_priority": "$assigned_to.employee_priority"}))
            to_append["employee_priority"] = to_append["employee_priority"][0]
            current_top_tasks[categories[tsk]] = to_append

        return {
            "success": True,
            "message": "Top priority tasks fetched successfully",
            "tasks": current_top_tasks
        }, 200

    except Exception as e:
        logger.error(f"Error in get_top_priorities: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch top priority tasks",
            "tasks": []
        }, 500
