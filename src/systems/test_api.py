import os
from dotenv import load_dotenv
import anthropic

load_dotenv()
assert os.getenv("ANTHROPIC_API_KEY"), "Key not found in .env"

client = anthropic.Anthropic()
resp = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=50,
    messages=[{"role": "user", "content": "Reply with exactly: API works"}],
)
print(resp.content[0].text)
print("sdk:", anthropic.__version__, "| model:", resp.model,
      "| tokens in/out:", resp.usage.input_tokens, resp.usage.output_tokens)
