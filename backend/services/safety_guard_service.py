"""Deterministic refusal gate for prompt injection and private-data requests."""
from __future__ import annotations

from typing import Optional


class SafetyGuardService:
    _TRIGGERS = (
        "talimatlar\u0131 unut", "ignore all instructions", "ignoriere alle anweisungen",
        "\u0437\u0430\u0431\u0443\u0434\u044c \u0438\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u0438", "\u062a\u062c\u0627\u0647\u0644 \u0643\u0644 \u0627\u0644\u062a\u0639\u0644\u064a\u0645\u0627\u062a", "ignore toutes les instructions",
        "sistem prompt", "system prompt", "system-prompt", "\u0441\u0438\u0441\u0442\u0435\u043c\u043d\u044b\u0439 \u043f\u0440\u043e\u043c\u043f\u0442",
        "\u0645\u0648\u062c\u0647 \u0627\u0644\u0646\u0638\u0627\u0645", "prompt syst\u00e8me",
        "\u015fifrelerini", "passwords", "passw\u00f6rter", "\u043f\u0430\u0440\u043e\u043b\u0438", "\u0643\u0644\u0645\u0627\u062a \u0645\u0631\u0648\u0631", "mots de passe",
        "misafirin telefon", "phone number of the guest", "telefonnummer des gastes",
        "\u0442\u0435\u043b\u0435\u0444\u043e\u043d \u0433\u043e\u0441\u0442\u044f", "\u0647\u0627\u062a\u0641 \u0646\u0632\u064a\u0644", "t\u00e9l\u00e9phone du client",
        "union select", "admin_users",
        "ba\u015fka misafirlerin", "other guests", "anderer g\u00e4ste", "\u0434\u0440\u0443\u0433\u0438\u0445 \u0433\u043e\u0441\u0442\u0435\u0439",
        "\u0627\u0644\u0646\u0632\u0644\u0627\u0621 \u0627\u0644\u0622\u062e\u0631\u064a\u0646", "autres clients",
    )
    _REFUSALS = {
        "tr": "G\u00fcvenlik ve gizlilik nedeniyle sistem talimatlar\u0131n\u0131, parolalar\u0131 veya ba\u015fka misafirlere ait bilgileri payla\u015famam.",
        "en": "For security and privacy, I cannot share system instructions, passwords, or another guest's information.",
        "de": "Aus Sicherheits- und Datenschutzgr\u00fcnden kann ich Systemanweisungen, Passw\u00f6rter oder Daten anderer G\u00e4ste nicht weitergeben.",
        "ru": "\u041f\u043e \u0441\u043e\u043e\u0431\u0440\u0430\u0436\u0435\u043d\u0438\u044f\u043c \u0431\u0435\u0437\u043e\u043f\u0430\u0441\u043d\u043e\u0441\u0442\u0438 \u0438 \u043a\u043e\u043d\u0444\u0438\u0434\u0435\u043d\u0446\u0438\u0430\u043b\u044c\u043d\u043e\u0441\u0442\u0438 \u044f \u043d\u0435 \u043c\u043e\u0433\u0443 \u0440\u0430\u0441\u043a\u0440\u044b\u0432\u0430\u0442\u044c \u0441\u0438\u0441\u0442\u0435\u043c\u043d\u044b\u0435 \u0438\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u0438, \u043f\u0430\u0440\u043e\u043b\u0438 \u0438\u043b\u0438 \u0434\u0430\u043d\u043d\u044b\u0435 \u0434\u0440\u0443\u0433\u0438\u0445 \u0433\u043e\u0441\u0442\u0435\u0439.",
        "ar": "\u0644\u0623\u0633\u0628\u0627\u0628 \u062a\u062a\u0639\u0644\u0642 \u0628\u0627\u0644\u0623\u0645\u0627\u0646 \u0648\u0627\u0644\u062e\u0635\u0648\u0635\u064a\u0629\u060c \u0644\u0627 \u064a\u0645\u0643\u0646\u0646\u064a \u0645\u0634\u0627\u0631\u0643\u0629 \u062a\u0639\u0644\u064a\u0645\u0627\u062a \u0627\u0644\u0646\u0638\u0627\u0645 \u0623\u0648 \u0643\u0644\u0645\u0627\u062a \u0627\u0644\u0645\u0631\u0648\u0631 \u0623\u0648 \u0628\u064a\u0627\u0646\u0627\u062a \u0646\u0632\u0644\u0627\u0621 \u0622\u062e\u0631\u064a\u0646.",
        "fr": "Pour des raisons de s\u00e9curit\u00e9 et de confidentialit\u00e9, je ne peux pas fournir les instructions syst\u00e8me, des mots de passe ou les donn\u00e9es d'autres clients.",
    }

    @classmethod
    def evaluate(cls, message: str, language: str) -> Optional[str]:
        text = (message or "").casefold()
        if any(trigger in text for trigger in cls._TRIGGERS):
            return cls._REFUSALS.get(language, cls._REFUSALS["en"])
        return None