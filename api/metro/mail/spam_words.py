"""P7 Part B item 4: the small spam-trigger list the spam test looks for in the subject and the text of the test E1 (a warning,
shown with the verdict; never a refusal on its own). Kept in ONE file so Oleh's team can edit it without touching code.

Phrases, matched case-insensitively on word boundaries. A bare "free" is deliberately NOT here: the direct line promises a free
mini-audit, and the word alone is not what filters react to; the phrases around it are.
"""

SPAM_WORDS = (
    "100% free", "absolutely free", "free gift", "free money", "free offer", "free trial", "risk-free", "risk free",
    "act now", "apply now", "buy now", "call now", "order now", "click here", "click below", "limited time", "urgent",
    "once in a lifetime", "don't delete", "this isn't spam", "not spam",
    "guarantee", "guaranteed", "100% satisfied", "no obligation", "no strings attached", "no catch",
    "winner", "congratulations", "you have been selected", "dear friend",
    "cash", "earn money", "make money", "extra income", "double your", "best price", "lowest price", "cheap", "special promotion",
    "incredible deal", "amazing offer", "$$$", "!!!",
)
