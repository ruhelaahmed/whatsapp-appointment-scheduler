import os
import json
import re
import logging
from typing import Dict, Any
from dotenv import load_dotenv
from openai import OpenAI
from app.config import OPENAI_API_KEY

# -------------------------------------------------------------------
# Setup
# -------------------------------------------------------------------
load_dotenv()
logger = logging.getLogger(__name__)

# Initialize OpenAI client (uses env variable OPENAI_API_KEY)
api_key = OPENAI_API_KEY or os.getenv("OPENAI_API_KEY")
if not api_key:
    raise EnvironmentError("OPENAI_API_KEY not set in app.config or environment")

client = OpenAI(api_key=api_key)

# Default model — you can change to gpt-4o-mini for cheaper, faster
model_name = os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini")

# -------------------------------------------------------------------
# Prompt
# -------------------------------------------------------------------
INTENT_PROMPT = """
You are an assistant that extracts scheduling intent and entities from user text for a single-doctor appointment system.

Return JSON ONLY with keys: intent, date, time, confirm, language, comment.
- intent: one of book, cancel, reschedule, info, confirm, unknown
- date: ISO date string if clear, or relative text if not (e.g., "tomorrow", "next Monday")
- time: clock-like string if present (e.g., "10:00", "3 pm"), else null
- confirm: true if user confirms a proposed booking or cancellation
- language: "en" or "es" depending on user message
- comment: short explanation for parser

Example:
User: "Yes, book tomorrow at 10am"
-> {"intent":"book","date":"tomorrow","time":"10:00","confirm":true,"language":"en","comment":"explicit book and time"}

Now parse this message:
"""

# -------------------------------------------------------------------
# NLP extraction function
# -------------------------------------------------------------------
def extract_nlp(message: str, language_hint: str = "en") -> Dict[str, Any]:
    prompt = INTENT_PROMPT + message
    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "You are a structured data extractor for doctor appointments."},
                {"role": "user", "content": prompt},
            ]
        )

        raw = response.choices[0].message.content.strip()

        # Try parsing JSON directly
        try:
            parsed = json.loads(raw)
        except Exception:
            # Try to extract JSON substring
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                parsed = json.loads(m.group(0))
            else:
                parsed = {
                    "intent": "unknown",
                    "date": None,
                    "time": None,
                    "confirm": False,
                    "language": language_hint,
                    "comment": f"unparseable model output: {raw}",
                }

        parsed["raw_model_output"] = raw
        return parsed

    except Exception as e:
        logger.error(f"NLP extraction failed: {e}")
        return {
            "intent": "unknown",
            "date": None,
            "time": None,
            "confirm": False,
            "language": language_hint,
            "comment": f"gpt error: {str(e)}",
        }
