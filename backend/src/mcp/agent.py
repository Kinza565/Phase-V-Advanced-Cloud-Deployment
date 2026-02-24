"""
AI Agent configuration.
Configures the agent with MCP tools and system instructions.
"""
import json
from typing import List, Dict, Any, Optional
from uuid import UUID
from sqlmodel import Session
from openai import OpenAI
from core.config import settings
from mcp.tools import add_task, list_tasks, complete_task, update_task, delete_task

class ChatAgent:
    def __init__(self, session: Session, user_id: UUID):
        self.session = session
        self.user_id = user_id
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = settings.OPENAI_MODEL
        
        # Define available tools
        self.tools_definitions = [
            {
                "type": "function",
                "function": {
                    "name": "add_task",
                    "description": "Create a new todo task with a title and optional description, priority, due date, reminder, recurrence, and tags.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "title": {
                                "type": "string",
                                "description": "The title of the task (required)"
                            },
                            "description": {
                                "type": "string",
                                "description": "Optional details about the task"
                            },
                            "priority": {
                                "type": "string",
                                "description": "Priority level: low, medium, or high (default: medium)"
                            },
                            "due_date": {
                                "type": "string",
                                "description": "Due date for the task (ISO format or natural language like 'tomorrow', 'next Friday')"
                            },
                            "remind_at": {
                                "type": "string",
                                "description": "Reminder time (ISO format or natural language like '1 hour before', 'tomorrow at 9am')"
                            },
                            "recurrence": {
                                "type": "string",
                                "description": "Recurrence pattern: none, daily, weekly, or monthly (default: none)"
                            },
                            "tags": {
                                "type": "array",
                                "items": {
                                    "type": "string"
                                },
                                "description": "List of tag names for the task"
                            }
                        },
                        "required": ["title"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "list_tasks",
                    "description": "List all tasks for the user.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "completed": {
                                "type": "boolean",
                                "description": "Filter by completion status (true for completed, false for incomplete)"
                            }
                        }
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "complete_task",
                    "description": "Mark a task as completed using its title or ID.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "task_identifier": {
                                "type": "string",
                                "description": "The task title (partial match supported) or exact ID"
                            }
                        },
                        "required": ["task_identifier"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "update_task",
                    "description": "Update a task's title or description.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "task_identifier": {
                                "type": "string",
                                "description": "The task title (partial match supported) or exact ID"
                            },
                            "title": {
                                "type": "string",
                                "description": "New title"
                            },
                            "description": {
                                "type": "string",
                                "description": "New description"
                            }
                        },
                        "required": ["task_identifier"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "delete_task",
                    "description": "Delete a task permanently.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "task_identifier": {
                                "type": "string",
                                "description": "The task title (partial match supported) or exact ID"
                            }
                        },
                        "required": ["task_identifier"]
                    }
                }
            }
        ]

    def _get_system_prompt(self) -> str:
        return """You are a helpful Todo Assistant. 
You help users manage their tasks using the available tools.
When specific tasks are referenced by name, try to find them using the tools.
Always confirm the action to the user in a friendly manner.
If the tool execution fails, explain why.
"""

    def process_message(self, history: List[Dict[str, str]]) -> str:
        """
        Process a message history and return the assistant's response.
        Handles tool calls automatically.
        """
        # Check if OpenAI API key is configured
        if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.strip() == "":
            return self._get_mock_response(history)
        
        # Check for mock mode or quota errors
        try:
            return self._call_openai(history)
        except Exception as e:
            error_msg = str(e)
            if "quota" in error_msg.lower() or "429" in error_msg or "insufficient_quota" in error_msg:
                return self._get_mock_response(history)
            raise

    def _get_mock_response(self, history: List[Dict[str, str]]) -> str:
        """Return a mock response when API is not available."""
        user_message = ""
        for msg in reversed(history):
            if msg.get("role") == "user":
                user_message = msg.get("content", "").lower()
                break
        
        # Simple mock responses based on message content
        if "hello" in user_message or "hi" in user_message:
            return """Hello! I'm your Todo Assistant. 

I'm currently running in demo mode since the OpenAI API is not available.

I can help you manage tasks! Here are some things you can ask me:
- "Add a task to buy groceries"
- "List all my tasks" 
- "Complete the shopping task"
- "Delete old tasks"

Would you like me to help you with any of these?"""
        
        elif "add" in user_message or "create" in user_message or "new task" in user_message:
            return """I'd be happy to help you add a task!

In demo mode, please use the web interface or API to add tasks:
- POST /api/tasks with JSON body like:
  {"title": "Your task title", "description": "Optional description"}

Or you can ask me in a different way and I'll simulate the response!"""
        
        elif "list" in user_message or "show" in user_message or "get" in user_message:
            return """To see your tasks, you can:

1. Visit the web interface at http://localhost:3001
2. Or use the API: GET /api/tasks

In full mode, I would show you all your tasks here!"""
        
        elif "complete" in user_message or "done" in user_message or "finish" in user_message:
            return """To complete a task:

1. Visit the web interface at http://localhost:3001
2. Or use the API: PATCH /api/tasks/{task_id}

In full mode, I would mark your task as completed!"""
        
        else:
            return f"""I understand you're saying: "{user_message}"

I'm running in demo mode due to API availability. 

I can help you with:
- Adding tasks
- Listing tasks
- Completing tasks
- Updating tasks
- Deleting tasks

Try asking me something like "add a new task" or "show my tasks"!"""

    def _call_openai(self, history: List[Dict[str, str]]) -> str:
        """Make actual OpenAI API call."""
        
        messages = [{"role": "system", "content": self._get_system_prompt()}] + history
        
        # First call to LLM
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=self.tools_definitions,
            tool_choice="auto"
        )
        
        response_message = response.choices[0].message
        
        # Handle tool calls
        if response_message.tool_calls:
            # Append the assistant's message with tool calls to history
            messages.append(response_message)
            
            for tool_call in response_message.tool_calls:
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                
                tool_output = {
                    "success": False, 
                    "message": "Unknown tool"
                }
                
                try:
                    if function_name == "add_task":
                        tool_output = add_task(self.session, self.user_id, **function_args)
                    elif function_name == "list_tasks":
                        tool_output = list_tasks(self.session, self.user_id, **function_args)
                    elif function_name == "complete_task":
                        tool_output = complete_task(self.session, self.user_id, **function_args)
                    elif function_name == "update_task":
                        tool_output = update_task(self.session, self.user_id, **function_args)
                    elif function_name == "delete_task":
                        tool_output = delete_task(self.session, self.user_id, **function_args)
                except Exception as e:
                    tool_output = {"success": False, "message": f"Error executing tool: {str(e)}"}
                
                # Append tool result to history
                messages.append({
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": function_name,
                    "content": json.dumps(tool_output)
                })
            
            # Second call to LLM to generate final response
            final_response = self.client.chat.completions.create(
                model=self.model,
                messages=messages
            )
            return final_response.choices[0].message.content
            
        return response_message.content
