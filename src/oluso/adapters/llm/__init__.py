"""LLM provider adapters. Each turns its vendor's SDK and errors into the core's terms.

Every adapter raises only ``oluso.core.llm.errors`` types, never vendor exceptions,
and never puts a prompt or a key in an error message.
"""
