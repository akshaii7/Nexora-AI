import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
from app.core.prompts import SYSTEM_PROMPT

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

print("Nexora AI Started!")

try:
    while True:
        prompt = input("\nYou: ")

        if prompt.lower().strip() == "exit":
            break

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT
            )
        )

        print("Nexora AI:", response.text)

except KeyboardInterrupt:
    print("\nNexora AI Stopped!")