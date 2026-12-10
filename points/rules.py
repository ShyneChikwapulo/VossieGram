"""What earns XP, and how much. This table is the only place amounts are decided.

Awards are only ever created on the server, from code that has already checked the
action really happened, so a client can never ask for XP or choose its own amount.
Real rules are added with the features that award them.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    amount: int
    daily_cap: int | None = None  # most awards per user per UTC day; None means no cap

    def __post_init__(self):
        if self.amount <= 0:
            raise ValueError('A rule must award a positive amount.')
        if self.daily_cap is not None and self.daily_cap <= 0:
            raise ValueError('A daily cap must be positive when set.')


POST_CREATED = 'post_created'
LIKE_RECEIVED = 'like_received'
ARTICLE_VOTED = 'article_voted'
ARTICLE_COMMENTED = 'article_commented'

RULES: dict[str, Rule] = {
    POST_CREATED: Rule(amount=10, daily_cap=5),
    LIKE_RECEIVED: Rule(amount=2, daily_cap=20),
    ARTICLE_VOTED: Rule(amount=1, daily_cap=10),
    ARTICLE_COMMENTED: Rule(amount=2, daily_cap=10),
}
