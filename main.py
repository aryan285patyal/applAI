from ollama import chat
r = chat( model="qwen3.5:9b", messages=[{"role": "user", "content": "Reply with only the word: ok"}], think=False, )
print(r.message.content)