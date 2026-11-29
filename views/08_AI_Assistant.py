"""Page 8 — AI Assistant (full page; same conversation as the floating widget)."""
from components.chat_panel import render_chat_page
from components.navigation import page_header

page_header("AI Logistics Analyst", "Ask about the data or the website · natural-language dashboard control (Google Gemini)")
render_chat_page("assistant")
