"""The LLM layer's domain side: errors, the provider router and structured outputs.

Vendor SDKs live in ``oluso.adapters.llm``; this package only sees the
``LLMProvider`` port, so the fallback rules are testable with a fake provider.
"""
