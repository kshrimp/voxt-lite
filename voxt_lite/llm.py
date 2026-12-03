"""Polish, Translate and Rewrite over any OpenAI-compatible chat API."""

from __future__ import annotations

import re

from openai import OpenAI

from . import config

_THINK = re.compile(r"<think>.*?</think>", re.S)

POLISH = """You clean up dictated text. Remove filler words, stutters and false starts, \
fix punctuation and capitalisation, and apply the speaker's self-corrections \
("no, I mean ..."). Keep the speaker's words, language, meaning and tone; do not \
summarise, answer, or add anything. If the text is a question or request, do not \
answer it: just clean it up. Reply with the cleaned text only.{terms}"""

TRANSLATE = """Translate the user's text into {target}. Keep names, code, numbers and \
formatting. Reply with the translation only.{terms}"""

REWRITE = """You are a writing assistant. The user gives a spoken instruction and, \
optionally, some selected text. If there is selected text, apply the instruction to it \
(rewrite, shorten, explain, answer questions about it, ...). If there is none, write \
what the instruction asks for. Reply with the result only, without preamble."""


def _terms_hint(terms: list[str]) -> str:
    return f"\n\nSpell these terms exactly like this when they occur: {', '.join(terms)}." if terms else ""


class LLM:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.client = OpenAI(
            base_url=cfg["base_url"], api_key=config.api_key(cfg) or "none", timeout=float(cfg["timeout_seconds"])
        )

    @property
    def enabled(self) -> bool:
        return bool(self.cfg["enabled"])

    def _chat(self, system: str, user: str) -> str:
        r = self.client.chat.completions.create(
            model=self.cfg["model"],
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.2,
        )
        return _THINK.sub("", r.choices[0].message.content or "").strip()

    def polish(self, text: str, terms: list[str]) -> str:
        out = self._chat(POLISH.format(terms=_terms_hint(terms)), text)
        return out or text

    def translate(self, text: str, target: str, terms: list[str]) -> str:
        return self._chat(TRANSLATE.format(target=target, terms=_terms_hint(terms)), text)

    def rewrite(self, instruction: str, selection: str) -> str:
        user = f"Instruction: {instruction}"
        if selection:
            user += f"\n\nSelected text:\n<<<\n{selection}\n>>>"
        return self._chat(REWRITE, user)
