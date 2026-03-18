"""
content_vault.py - A library of unique, specific seeds to ensure no two tweets are alike.
Each seed is a tuple: (Category, Specific Fact/Insight, Suggested Data Point)

CUSTOMIZE THIS FILE for your handle's niche. Replace the placeholder seeds
below with niche-specific, data-driven content seeds.
"""

import random

# Starter seeds — REPLACE these with your niche-specific content
SEEDS = [
    ("Getting Started", "Placeholder seed — replace with niche-specific content", "Add a data point here"),
    ("Tip", "Add at least 30-50 unique seeds for best results", "Each seed should have a specific fact and data point"),
    ("Strategy", "Seeds should be specific and data-driven, not generic", "Include real numbers and statistics"),
]


def get_unique_seed(used_indices):
    """Pick a seed that hasn't been used yet."""
    available_indices = [i for i in range(len(SEEDS)) if i not in used_indices]
    if not available_indices:
        return None, None

    idx = random.choice(available_indices)
    return idx, SEEDS[idx]
