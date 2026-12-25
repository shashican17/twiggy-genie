"""Catch allergies stated in chat (English or Hinglish), so code enforces them, not the model."""
import re

WORDS = {
    "peanut": r"peanuts?|mo?u?ngfali|moongphali",
    "dairy": r"dairy|milk|doodh",
    "gluten": r"gluten|gehun",
    "egg": r"eggs?|ande?y?|anda",
    "soy": r"soya?",
    "shellfish": r"shellfish|prawns?|jhinga",
    "tree_nut": r"tree ?nuts?|cashews?|kaju|badam|almonds?",
}
NUTS = r"nuts?"


def stated_allergens(text: str) -> set[str]:
    """Errs towards restricting: a false match hides dishes, a miss could harm."""
    low, found = text.lower(), set()
    for allergen, word in [*WORDS.items(), ("nuts", NUTS)]:
        before = rf"\b(?:no|without|bina|allergic to|allergy to)\s+(?:any\s+)?(?:{word})\b"
        after = rf"\b(?:{word})(?:\s+(?:bilkul|se|ki))*[\s-]+(?:nahi|nahin|mat|allergy|free)\b"
        if re.search(before, low) or re.search(after, low):
            found |= {"peanut", "tree_nut"} if allergen == "nuts" else {allergen}
    return found
