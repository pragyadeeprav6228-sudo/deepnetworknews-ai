import os
from datetime import datetime
from google import genai

def generate_bilingual_news():
  api_key = os.environ.get("GEMINI_API_KEY")
  if not api_key:
    raise ValueError("GEMINI_API_KEY environment variable is not set.")

  client = genai.Client(api_key=api_key)
  today = datetime.utcnow().strftime("%Y-%m-%d")

  prompt = (
      f"Generate a concise daily news digest for {today} covering top global "
      "technology, AI, and India news. Provide the output in bilingual format: "
      "first in English, followed by a Hindi (Devanagari) translation/summary."
  )

  response = client.models.generate_content(
      model="gemini-2.5-flash",
      contents=prompt,
  )

  os.makedirs("news", exist_ok=True)
  output_path = f"news/{today}.md"
  with open(output_path, "w", encoding="utf-8") as f:
    f.write(f"# Daily Bilingual News ({today})\n\n")
    f.write(response.text)

  print(f"News generated and saved to {output_path}")

if __name__ == "__main__":
  generate_bilingual_news()
