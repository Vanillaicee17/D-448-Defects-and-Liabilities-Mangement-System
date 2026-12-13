import json


class FakeLLM:
    """Stands in for ollama.Client; records calls and returns canned responses."""

    def __init__(self, content=None, tool_calls=None, exc=None):
        self.content = content
        self.tool_calls = tool_calls
        self.exc = exc
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        content = self.content if isinstance(self.content, str) else json.dumps(self.content or {})
        return {"message": {"role": "assistant", "content": content, "tool_calls": self.tool_calls}}


class FakePDFHandler:
    def __init__(self, text, confidence=1.0):
        self.text, self.confidence = text, confidence

    def process_pdf(self, file_bytes):
        return {"text": self.text, "confidence": self.confidence}
