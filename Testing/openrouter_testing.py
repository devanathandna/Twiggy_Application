from openai import OpenAI
from datetime import datetime
import time

client = OpenAI(api_key="your_key", base_url="https://openrouter.ai/api/v1")
MODEL = "nvidia/nemotron-3.5-lightning:free"

def log(message):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}")

try:
    log(f"Request started | Model: {MODEL}")
    start = time.perf_counter()

    stream = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Hello! Introduce yourself."}],
        stream=True,
        extra_body={
            "provider": {
                "sort": {"by": "throughput"}
            }
        }
    )

    print("\nResponse: ", end="", flush=True)

    for chunk in stream:
        content = chunk.choices[0].delta.content
        if content:
            print(content, end="", flush=True)

    print()
    log(f"Request completed | Duration: {time.perf_counter() - start:.2f}s")

except Exception as e:
    log(f"Request failed | {e}")