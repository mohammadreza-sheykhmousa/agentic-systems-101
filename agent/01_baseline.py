import anthropic
from dotenv import load_dotenv

load_dotenv()                      # loads .env into environment variables
client = anthropic.Anthropic()     # reads ANTHROPIC_API_KEY from the environment

resp = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=1024,
    output_config={"effort": "low"},   # less hidden thinking = cheaper
    messages=[{"role": "user", "content": "What tasks do I have on my list today?"}],
)
print(resp.stop_reason, resp.usage)
for b in resp.content:
    print(b.type, "|", getattr(b, "text", ""))
