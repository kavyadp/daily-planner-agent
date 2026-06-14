import json
from datetime import datetime
import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# ── Schedule stored in memory ────────────────────────────
schedule = []

# ── Tool functions ───────────────────────────────────────
def get_current_time():
    now = datetime.now()
    return {
        "current_time": now.strftime("%Y-%m-%d %H:%M"),
        "day": now.strftime("%A")
    }

def add_to_schedule(task_name, start_time, end_time, priority):
    schedule.append({
        "task": task_name,
        "start": start_time,
        "end": end_time,
        "priority": priority
    })
    return {
        "success": True,
        "message": f"Added '{task_name}' from {start_time} to {end_time} [{priority} priority]"
    }

def check_conflicts():
    conflicts = []
    for i in range(len(schedule)):
        for j in range(i + 1, len(schedule)):
            t1 = schedule[i]
            t2 = schedule[j]
            if not (t1["end"] <= t2["start"] or t2["end"] <= t1["start"]):
                conflicts.append(
                    f"'{t1['task']}' ({t1['start']}-{t1['end']}) "
                    f"overlaps with '{t2['task']}' ({t2['start']}-{t2['end']})"
                )
    if conflicts:
        return {"conflicts_found": True, "conflicts": conflicts}
    return {"conflicts_found": False, "message": "No conflicts found!"}

def process_tool_call(tool_name, tool_input):
    if tool_name == "get_current_time":
        return get_current_time()
    elif tool_name == "add_to_schedule":
        return add_to_schedule(**tool_input)
    elif tool_name == "check_conflicts":
        return check_conflicts()

# ── Tool definitions for Groq ────────────────────────────
tools = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Get the current date and time",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_schedule",
            "description": "Add a task to the daily schedule with a specific time slot",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_name": {"type": "string", "description": "Name of the task"},
                    "start_time": {"type": "string", "description": "Start time in HH:MM format e.g. 09:00"},
                    "end_time": {"type": "string", "description": "End time in HH:MM format e.g. 10:00"},
                    "priority": {"type": "string", "enum": ["high", "medium", "low"]}
                },
                "required": ["task_name", "start_time", "end_time", "priority"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_conflicts",
            "description": "Check if any tasks in the schedule overlap with each other",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    }
]

# ── The Agent Loop ───────────────────────────────────────
def run_planner_agent(user_tasks):
    print("\n🤖 Agent is thinking and planning your day...\n")

    system_prompt = """You are a smart daily planner agent. Your job is to:
1. First call get_current_time to know what time it is now
2. Analyze all tasks the user gave you (deadlines + durations)
3. Prioritize by deadline urgency — closest deadline = highest priority
4. Call add_to_schedule for each task in a smart time slot
5. Call check_conflicts to find any overlapping tasks
6. Warn the user clearly about any conflicts found
7. Present a final clean schedule

Rules:
- Leave 10 min breaks between tasks
- Start scheduling from current time onwards
- High priority tasks go first
- Always check conflicts at the end"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_tasks}
    ]

    # ── Agent loop ───────────────────────────────────────
    while True:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages,
            tools=tools,
            tool_choice="auto",
            max_tokens=4096
        )

        msg = response.choices[0].message

        # Agent finished — print final plan
        if not msg.tool_calls:
            print("\n" + "="*50)
            print("         📅 YOUR DAILY PLAN")
            print("="*50)
            print(msg.content)
            break

        # Agent wants to use a tool
        messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})

        for tool_call in msg.tool_calls:
            tool_name = tool_call.function.name
            tool_input = json.loads(tool_call.function.arguments)

            print(f"  🔧 Using tool: {tool_name}  →  {tool_input}")
            result = process_tool_call(tool_name, tool_input)
            print(f"     Result: {result}\n")

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result)
            })

# ── Main entry point ─────────────────────────────────────
if __name__ == "__main__":
    print("="*50)
    print("       DAILY PLANNER AGENT 🗓️")
    print("="*50)
    print("\nEnter your tasks one by one.")
    print("Format:  task name, deadline, how long it takes")
    print("Example: Submit report, 3pm, 1 hour")
    print("\nType 'done' when finished.\n")

    tasks = []
    while True:
        task = input("  Task: ").strip()
        if task.lower() == "done":
            break
        if task:
            tasks.append(task)

    if not tasks:
        print("No tasks entered. Exiting.")
    else:
        task_list = "\n".join([f"- {t}" for t in tasks])
        prompt = f"Plan my day with these tasks:\n{task_list}"
        run_planner_agent(prompt)